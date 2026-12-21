import asyncio
import logging
import math
from typing import Protocol, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from backend.app.config import Settings

VECTOR_SIZE = 768
Model = TypeVar("Model", bound=BaseModel)
logger = logging.getLogger("deskpilot.provider")


class ProviderUnavailable(Exception):
    pass


class Embedder(Protocol):
    async def embed(self, content: list[str], *, title: str | None = None) -> list[list[float]]: ...


class Generator(Protocol):
    async def structured(self, instructions: str, data: str, schema: type[Model]) -> Model: ...


class Gemini:
    def __init__(self, config: Settings) -> None:
        self.config = config
        self.client: genai.Client | None = None

    def connection(self) -> genai.Client:
        key = self.config.gemini_api_key.get_secret_value()
        if not key:
            raise ProviderUnavailable("Gemini API key is missing.")
        if self.client is None:
            self.client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=15000))
        return self.client

    async def close(self) -> None:
        if self.client:
            await self.client.aio.aclose()
            self.client.close()

    async def embed(self, content: list[str], *, title: str | None = None) -> list[list[float]]:
        model = self.config.gemini_embedding_model
        legacy = model.removeprefix("models/") == "gemini-embedding-001"
        task = ("RETRIEVAL_DOCUMENT" if title else "RETRIEVAL_QUERY") if legacy else None
        formatted = [
            item
            if legacy
            else f"title: {title} | text: {item}"
            if title
            else f"task: search result | query: {item}"
            for item in content
        ]
        try:
            async with asyncio.timeout(20):
                response = await self.connection().aio.models.embed_content(
                    model=model,
                    contents=[
                        types.Content(parts=[types.Part.from_text(text=item)]) for item in formatted
                    ],
                    config=types.EmbedContentConfig(
                        task_type=task,
                        title=title if legacy else None,
                        output_dimensionality=VECTOR_SIZE,
                    ),
                )
            vectors = [item.values or [] for item in response.embeddings or []]
            if len(vectors) != len(content) or any(
                len(vector) != VECTOR_SIZE
                or not all(math.isfinite(n) for n in vector)
                or not any(vector)
                for vector in vectors
            ):
                raise ValueError("Invalid vector response")
            return vectors
        except Exception as exc:
            logger.warning(
                "Gemini embedding failed: type=%s code=%s",
                type(exc).__name__,
                getattr(exc, "code", None),
            )
            raise ProviderUnavailable("Policy embedding is unavailable.") from None

    async def structured(self, instructions: str, data: str, schema: type[Model]) -> Model:
        try:
            async with asyncio.timeout(20):
                response = await self.connection().aio.models.generate_content(
                    model=self.config.gemini_chat_model,
                    contents=data,
                    config=types.GenerateContentConfig(
                        system_instruction=instructions,
                        response_mime_type="application/json",
                        response_json_schema=schema.model_json_schema(),
                        temperature=0.1,
                    ),
                )
            return schema.model_validate_json(response.text or "")
        except Exception as exc:
            logger.warning(
                "Gemini generation failed: type=%s code=%s",
                type(exc).__name__,
                getattr(exc, "code", None),
            )
            raise ProviderUnavailable("Policy answer generation is unavailable.") from None
