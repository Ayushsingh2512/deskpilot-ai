"""Single free web service: public API/UI, private loopback MCP and remote Postgres."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def main() -> int:
    env = os.environ.copy()
    admin = make_url(env["RENDER_DB_URL"]).set(drivername="postgresql+psycopg")
    env.update(
        DEPLOYMENT_MODE="true",
        SECURE_COOKIE="true",
        ALLOWED_ORIGINS=env["RENDER_EXTERNAL_URL"].rstrip("/"),
        ADMIN_DATABASE_URL=admin.render_as_string(hide_password=False),
        MCP_URL="http://127.0.0.1:8001/mcp",
    )
    for name, role, key in (
        ("DATABASE_URL", "desk_policy", "POLICY_DB_PASSWORD"),
        ("READER_DATABASE_URL", "desk_reader", "READER_DB_PASSWORD"),
        ("WRITER_DATABASE_URL", "desk_writer", "WRITER_DB_PASSWORD"),
    ):
        env[name] = admin.set(username=role, password=env[key]).render_as_string(
            hide_password=False
        )
    if not env.get("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY is required for public demo")
    for command in (
        ["alembic", "upgrade", "head"],
        ["-m", "backend.app.bootstrap"],
        ["-m", "backend.app.rag"],
    ):
        cmd = command if command[0] == "alembic" else [sys.executable, *command]
        subprocess.run(cmd, env=env, check=True)
    expected_documents = len(list(Path("data/policies").glob("*.md")))
    signature = (
        f"v1:{env.get('GEMINI_EMBEDDING_MODEL', 'gemini-embedding-2')}:768:"
        f"{env.get('CHUNK_WORDS', '180')}:{env.get('CHUNK_OVERLAP', '30')}"
    )
    engine = create_engine(admin)
    try:
        with engine.connect() as connection:
            indexed = connection.scalar(
                text("""
                SELECT count(*) FROM policy_documents d
                WHERE d.index_signature = :signature
                  AND EXISTS (SELECT 1 FROM policy_chunks c WHERE c.document_id = d.id)
            """),
                {"signature": signature},
            )
        if not expected_documents or indexed != expected_documents:
            raise SystemExit("Policy indexing incomplete; public web service not started")
    finally:
        engine.dispose()
    # Neither runtime subprocess needs the owner database credential.
    for key in ("ADMIN_DATABASE_URL", "RENDER_DB_URL"):
        env.pop(key, None)
    mcp = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "mcp_server.server:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8001",
            "--no-access-log",
        ],
        env=env,
    )
    web = None
    try:
        for _ in range(80):
            if mcp.poll() is not None:
                return 1
            try:
                with socket.create_connection(("127.0.0.1", 8001), timeout=1):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            return 1
        web = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "deploy.web:app",
                "--host",
                "0.0.0.0",
                "--port",
                env.get("PORT", "10000"),
                "--no-access-log",
            ],
            env=env,
        )
        while mcp.poll() is None and web.poll() is None:
            time.sleep(0.5)
        return web.returncode or 1
    finally:
        for child in (web, mcp):
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()


if __name__ == "__main__":
    raise SystemExit(main())
