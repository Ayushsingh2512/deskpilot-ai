import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pgvector.sqlalchemy import Vector
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.app.config import ROOT, Settings, settings
from backend.app.contracts import Chunk, Citation
from backend.app.db import database
from backend.app.guardrails import INJECTION, normalize, redact
from backend.app.providers import VECTOR_SIZE, Embedder, Gemini, ProviderUnavailable

logger = logging.getLogger("deskpilot.rag")
HEADLINE = re.compile(r"^##\s+(.+)$", re.M)


@dataclass(frozen=True)
class Policy:
    id: str
    title: str
    version: str
    department: str
    effective_date: date
    body: str
    content_hash: str


def load_policy(path: Path) -> Policy:
    metadata, body = path.read_text(encoding="utf-8").strip().split("\n\n", 1)
    header = json.loads(metadata)
    clean_body = "\n".join(normalize(line) for line in body.splitlines()).strip()
    canonical = json.dumps(header, sort_keys=True) + "\n" + clean_body
    return Policy(
        id=header["id"],
        title=header["title"],
        version=header["version"],
        department=header["department"],
        effective_date=date.fromisoformat(header["effective_date"]),
        body=clean_body,
        content_hash=hashlib.sha256(canonical.encode()).hexdigest(),
    )


def chunk_policy(policy: Policy, size: int, overlap: int) -> list[tuple[str, str]]:
    if not 0 <= overlap < size:
        raise ValueError("Chunk overlap must be smaller than the chunk size")
    sections = list(HEADLINE.finditer(policy.body))
    chunks: list[tuple[str, str]] = []
    for idx, section in enumerate(sections):
        end = sections[idx + 1].start() if idx + 1 < len(sections) else len(policy.body)
        words = policy.body[section.end() : end].split()
        for start in range(0, len(words), size - overlap):
            payload = " ".join(words[start : start + size])
            chunks.append((section.group(1), payload))
            if start + size >= len(words):
                break
    return list(dict.fromkeys(chunks))


def signature(config: Settings) -> str:
    return f"v1:{config.gemini_embedding_model}:{VECTOR_SIZE}:{config.chunk_words}:{config.chunk_overlap}"


class Evidence(BaseModel):
    chunk_id: str = Field(min_length=1, max_length=100)
    quote: str = Field(min_length=18, max_length=450)


class GroundedDraft(BaseModel):
    supported: bool
    answer: str = Field(max_length=2000)
    evidence: list[Evidence] = Field(max_length=5)


def verified_citations(draft: GroundedDraft, retrieved: list[Chunk]) -> list[Citation]:
    if not draft.supported or not draft.answer.strip() or not draft.evidence:
        return []
    by_id = {chunk.id: chunk for chunk in retrieved}
    citations: list[Citation] = []
    seen: set[str] = set()
    for item in draft.evidence:
        chunk = by_id.get(item.chunk_id)
        quote = " ".join(normalize(item.quote).split())
        if chunk is None or not quote or quote not in chunk.content:
            return []
        if chunk.id not in seen:
            citations.append(
                Citation(
                    chunk_id=chunk.id,
                    title=redact(chunk.title),
                    section=redact(chunk.section),
                    version=redact(chunk.version),
                    excerpt=redact(quote),
                    document_id=chunk.id.split(":", 1)[0],
                )
            )
            seen.add(chunk.id)
    return citations


class Policies:
    def __init__(self, db: AsyncEngine, embedder: Embedder, config: Settings) -> None:
        self.db = db
        self.embedder = embedder
        self.config = config

    async def search(self, question: str) -> list[Chunk]:
        async with self.db.connect() as conn:
            has_index = await conn.scalar(
                text("""
                SELECT EXISTS (SELECT 1 FROM policy_documents WHERE index_signature=:signature)
            """),
                {"signature": signature(self.config)},
            )
            if not has_index:
                raise ProviderUnavailable("Policy index is unavailable.")
        (vector,) = await self.embedder.embed([question])
        query = text("""
            SELECT c.id, d.title, d.version, c.section, c.content,
                   c.embedding <=> :embedding AS distance
            FROM policy_chunks c JOIN policy_documents d ON c.document_id=d.id
            WHERE d.index_signature=:signature
            ORDER BY c.embedding <=> :embedding LIMIT 10
        """).bindparams(bindparam("embedding", type_=Vector(VECTOR_SIZE)))
        async with self.db.connect() as conn:
            result = await conn.execute(
                query, {"embedding": vector, "signature": signature(self.config)}
            )
            selected = [
                Chunk.model_validate(row)
                for row in result.mappings()
                if row["distance"] <= self.config.retrieval_max_distance
                and not INJECTION.search(" ".join(f"{row['section']} {row['content']}".split()))
            ][:5]
            logger.info("Policy retrieval candidates: %s", [chunk.id for chunk in selected])
            return selected

    async def ingest(self, policy: Policy, *, index: bool) -> int:
        version = signature(self.config) if index else "unindexed"
        async with self.db.connect() as conn:
            current = await conn.execute(
                text("""
                SELECT content_hash, index_signature FROM policy_documents WHERE id=:id
            """),
                {"id": policy.id},
            )
            row = current.first()
            if (
                row
                and row.content_hash == policy.content_hash
                and (row.index_signature == version or not index)
            ):
                return 0
        chunks = (
            chunk_policy(policy, self.config.chunk_words, self.config.chunk_overlap)
            if index
            else []
        )
        vectors = (
            await self.embedder.embed(
                [f"{section}\n{content}" for section, content in chunks],
                title=policy.title,
            )
            if chunks
            else []
        )
        async with self.db.begin() as conn:
            await conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:id))"), {"id": policy.id}
            )
            existing = await conn.execute(
                text("""
                SELECT content_hash, index_signature FROM policy_documents WHERE id=:id
            """),
                {"id": policy.id},
            )
            row = existing.first()
            if (
                row
                and row.content_hash == policy.content_hash
                and (row.index_signature == version or not index)
            ):
                return 0
            await conn.execute(
                text("""
                INSERT INTO policy_documents (id,title,version,department,effective_date,content_hash,
                index_signature,body) VALUES (:id,:title,:version,:department,:effective_date,
                :content_hash,:idx,:body)
                ON CONFLICT (id) DO UPDATE SET title=excluded.title,version=excluded.version,
                department=excluded.department,effective_date=excluded.effective_date,
                content_hash=excluded.content_hash,index_signature=excluded.index_signature,
                body=excluded.body
            """),
                {**policy.__dict__, "idx": version},
            )
            await conn.execute(
                text("DELETE FROM policy_chunks WHERE document_id=:id"), {"id": policy.id}
            )
            insert = text("""
                INSERT INTO policy_chunks (id,document_id,ordinal,section,content,embedding)
                VALUES (:id,:doc,:ordinal,:section,:content,:embedding)
            """).bindparams(bindparam("embedding", type_=Vector(VECTOR_SIZE)))
            values: list[dict[str, Any]] = [
                {
                    "id": f"{policy.id}:{policy.content_hash[:10]}:{ordinal}",
                    "doc": policy.id,
                    "ordinal": ordinal,
                    "section": section,
                    "content": content,
                    "embedding": vector,
                }
                for ordinal, ((section, content), vector) in enumerate(
                    zip(chunks, vectors, strict=True)
                )
            ]
            if values:
                await conn.execute(insert, values)
        return len(chunks)


async def ingest_all() -> None:
    config = settings()
    engine = database(config.admin_database_url)
    provider = Gemini(config)
    policies = Policies(engine, provider, config)
    indexed = 0
    failures = 0
    paths = sorted((ROOT / "data" / "policies").glob("*.md"))
    if not paths:
        raise SystemExit("No policy files were found.")
    has_key = bool(config.gemini_api_key.get_secret_value())
    try:
        for path in paths:
            policy = load_policy(path)
            try:
                indexed += await policies.ingest(policy, index=has_key)
            except ProviderUnavailable:
                failures += 1
                await policies.ingest(policy, index=False)
        print(f"Processed {len(paths)} documents and inserted {indexed} vector chunks.")
        if not has_key or failures:
            print(f"Vector indexing incomplete. Gemini key present={has_key}, failures={failures}.")
    except SQLAlchemyError:
        raise SystemExit(
            "Policy ingestion could not connect to the database or write its catalog."
        ) from None
    finally:
        await provider.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(ingest_all(), loop_factory=asyncio.SelectorEventLoop)
