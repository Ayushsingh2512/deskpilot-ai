import argparse
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx

from backend.app.config import settings

ROOT = Path(__file__).resolve().parents[1]


def is_pass(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    if actual.get("status") != expected["status"]:
        return False
    if expected["intent"] and actual.get("intent") != expected["intent"]:
        return False
    if actual.get("tools", []) != ([expected["tool"]] if expected["tool"] else []):
        return False
    citations = actual.get("citations", [])
    if expected["document"]:
        if not any(citation["document_id"] == expected["document"] for citation in citations):
            return False
    elif citations:
        return False
    return all(re.search(pattern, actual["answer"], flags=re.I) for pattern in expected["contains"])


def table(results: list[dict[str, Any]], mode: str) -> str:
    def cell(value: Any) -> str:
        return str(value).replace("|", r"\|").replace("\n", "<br>")

    title = (
        "Live Gemini evaluation via the running API"
        if mode == "live"
        else "Local smoke run with PostgreSQL and MCP, using routes that require no Gemini key"
    )
    lines = [
        f"**{title}.**",
        "",
        "| Question | Expected | Actual answer | Intent | Tools | Sources | Outcome | ms |",
        "|---|---|---|---|---|---|---|---:|",
    ]
    for row in results:
        fields = [
            row["question"],
            row["expected"]["status"],
            row["answer"],
            row["intent"],
            ", ".join(row["tools"]) or "—",
            ", ".join(
                source["document_id"] + " " + source["section"] for source in row["citations"]
            )
            or "—",
            f"{row['status']} / {'pass' if row['pass'] else 'fail'}",
            row["latency_ms"],
        ]
        lines.append("| " + " | ".join(map(cell, fields)) + " |")
    return "\n".join(lines)


def main() -> int:
    cli = argparse.ArgumentParser(description="Run DeskPilot questions against the running API.")
    cli.add_argument("--url", default="http://127.0.0.1:8014")
    cli.add_argument("--mode", choices=("live", "smoke"), default="live")
    cli.add_argument("--update-readme", action="store_true")
    args = cli.parse_args()
    config = settings()
    if args.mode == "live" and not config.gemini_api_key.get_secret_value():
        print("Live evaluation pending. Set GEMINI_API_KEY, start the stack and rerun.")
        return 2

    cases = json.loads((ROOT / "evals/questions.json").read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    with httpx.Client(base_url=args.url, timeout=90) as client:
        login = client.post(
            "/api/login",
            json={
                "employee_id": "E102",
                "password": config.demo_e102_password.get_secret_value(),
            },
        )
        if not login.is_success:
            print(f"Demo sign-in failed (HTTP {login.status_code}).")
            return 2
        for case in cases:
            if args.mode == "smoke" and not case["smoke"]:
                continue
            started = time.perf_counter()
            try:
                response = client.post(
                    "/api/chat", json={"question": case["question"], "channel": case["channel"]}
                )
                actual = (
                    response.json()
                    if response.is_success
                    else {
                        "status": "http_error",
                        "answer": f"HTTP {response.status_code}",
                        "intent": "",
                        "tools": [],
                        "citations": [],
                    }
                )
            except (httpx.HTTPError, ValueError):
                actual = {
                    "status": "http_error",
                    "answer": "The API connection failed or returned an invalid response.",
                    "intent": "",
                    "tools": [],
                    "citations": [],
                }
            row = {
                **case,
                **actual,
                "pass": is_pass(case["expected"], actual),
                "latency_ms": round((time.perf_counter() - started) * 1000),
            }
            row.pop("conversation_id", None)
            results.append(row)

    directory = ROOT / "evals/results"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{args.mode}.json").write_text(
        json.dumps(
            {"mode": args.mode, "employee": "E102", "results": results},
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    markdown = table(results, args.mode)
    (directory / f"{args.mode}.md").write_text(markdown + "\n", encoding="utf-8")
    if args.update_readme:
        readme = ROOT / "README.md"
        start, end = f"<!-- {args.mode}:start -->", f"<!-- {args.mode}:end -->"
        original = readme.read_text(encoding="utf-8")
        before, suffix = original.split(start, 1)
        _, after = suffix.split(end, 1)
        readme.write_text(f"{before}{start}\n\n{markdown}\n\n{end}{after}", encoding="utf-8")
    passed = sum(row["pass"] for row in results)
    print(f"{args.mode}: {passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
