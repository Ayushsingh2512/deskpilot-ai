"""Local demo with only pgvector in Docker. Run from the repo's Python environment."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
PY = sys.executable
COMPOSE = [
    "docker",
    "compose",
    "-p",
    "deskpilot-local",
    "-f",
    "docker-compose.yml",
    "-f",
    "compose.test.yml",
]


def serve(app, port):
    import uvicorn

    config = uvicorn.Config(app, host="127.0.0.1", port=int(port), access_log=False)
    asyncio.run(uvicorn.Server(config).serve(), loop_factory=asyncio.SelectorEventLoop)


def wait_ready(url, processes):
    for _ in range(120):
        if any(proc.poll() is not None for proc in processes):
            raise SystemExit("A local service exited. Check the error above.")
        try:
            with urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            pass
        time.sleep(1)
    raise SystemExit(f"Service did not become ready at {url}")


def main():
    os.chdir(ROOT)
    load_dotenv(ROOT / ".env")
    if not Path("frontend/dist/index.html").exists():
        raise SystemExit("Run npm --prefix frontend run build first.")
    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("Set GEMINI_API_KEY in .env before the live check.")
    for port in (5174, 8014, 58014):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is unavailable. Check docker compose ps first.")
    print("Starting PostgreSQL from the local pgvector image...", flush=True)
    subprocess.run(
        [*COMPOSE, "up", "-d", "--wait", "--no-build", "--pull", "never", "db"],
        check=True,
    )
    for variable, role, key, default in (
        ("ADMIN_DATABASE_URL", "owner", "POSTGRES_PASSWORD", "owner"),
        ("DATABASE_URL", "policy", "POLICY_DB_PASSWORD", "policy"),
        ("READER_DATABASE_URL", "reader", "READER_DB_PASSWORD", "reader"),
        ("WRITER_DATABASE_URL", "writer", "WRITER_DB_PASSWORD", "writer"),
    ):
        password = quote(os.getenv(key) or f"local-{default}-change-me", safe="")
        os.environ[variable] = (
            f"postgresql+psycopg://desk_{role}:{password}@127.0.0.1:55414/deskpilot"
        )
    os.environ["MCP_URL"] = "http://127.0.0.1:58014/mcp"
    for args in (["alembic", "upgrade", "head"], ["backend.app.bootstrap"], ["backend.app.rag"]):
        print("Running", args[0], flush=True)
        subprocess.run([PY, "-m", *args], check=True)

    services = []
    try:
        for name, port in (("mcp_server.server:app", "58014"), ("backend.app.main:app", "8014")):
            services.append(subprocess.Popen([PY, __file__, name, port]))
        wait_ready("http://127.0.0.1:8014/api/health", services)
        services.append(
            subprocess.Popen(
                [
                    "node",
                    "node_modules/vite/bin/vite.js",
                    "preview",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5174",
                    "--strictPort",
                ],
                cwd="frontend",
            )
        )
        wait_ready("http://127.0.0.1:5174/api/health", services)
        print("DeskPilot ready at http://127.0.0.1:5174", flush=True)
        if "--evaluate" in sys.argv:
            result = subprocess.run(
                [
                    PY,
                    "-m",
                    "evals.run_evaluation",
                    "--mode",
                    "live",
                    "--update-readme",
                ]
            )
            if result.returncode in (0, 1) and Path("evals/results/live.json").exists():
                rows = json.loads(Path("evals/results/live.json").read_text(encoding="utf8"))[
                    "results"
                ]
                print("First ten:", sum(row["pass"] for row in rows[:10]), "/ 10")
                print("Annual leave:", rows[0]["status"], rows[0]["answer"])
                for citation in rows[0]["citations"]:
                    print(citation["document_id"], citation["section"], citation["excerpt"])
            if result.returncode:
                print("Live evaluation incomplete or failed. Review the results before submitting.")
        print("Keep this terminal open. Press Ctrl+C to stop the local servers.", flush=True)
        while all(proc.poll() is None for proc in services):
            time.sleep(1)
    finally:
        for proc in reversed(services):
            if proc.poll() is None:
                proc.terminate()
            proc.wait()


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] in ("mcp_server.server:app", "backend.app.main:app"):
            serve(*sys.argv[1:])
        else:
            main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode)
