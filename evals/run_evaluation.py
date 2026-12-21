import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from backend.app.config import settings

ROOT = Path(__file__).resolve().parents[1]


def provider_failed(actual: dict[str, Any]) -> bool:
    return any(
        event
        in {
            "Policy embedding unavailable",
            "Policy generation unavailable",
            "Policy classification unavailable",
        }
        for event in actual.get("activity", [])
    )


def is_pass(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    if provider_failed(actual):
        return False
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
    cli.add_argument("--case", action="append", default=[])
    cli.add_argument("--run-name", default=None)
    cli.add_argument("--expanded", action="store_true")
    args = cli.parse_args()
    config = settings()
    if args.mode == "live" and not config.gemini_api_key.get_secret_value():
        print("Live evaluation pending. Set GEMINI_API_KEY, start the stack and rerun.")
        return 2

    cases = json.loads((ROOT / "evals/questions.json").read_text(encoding="utf-8"))
    if args.expanded:
        cases += json.loads((ROOT / "evals/expanded.json").read_text(encoding="utf-8"))
    if args.case:
        cases = [case for case in cases if case["id"] in args.case]
    if not cases:
        cli.error("No matching evaluation cases")
    results: list[dict[str, Any]] = []
    conversations: dict[str, str] = {}

    with httpx.Client(base_url=args.url, timeout=90) as client:
        try:
            login = client.post(
                "/api/login",
                json={
                    "employee_id": "E102",
                    "password": config.demo_e102_password.get_secret_value(),
                },
            )
        except httpx.HTTPError:
            print("Demo API is unreachable; no evaluation was run.")
            return 2
        if not login.is_success:
            print(f"Demo sign-in failed (HTTP {login.status_code}).")
            return 2
        for case in cases:
            if args.mode == "smoke" and not case["smoke"]:
                continue
            started = time.perf_counter()
            group = case.get("conversation")
            payload = {"question": case["question"], "channel": case["channel"]}
            if group in conversations:
                payload["conversation_id"] = conversations[group]
            try:
                response = client.post("/api/chat", json=payload)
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
            if group and actual.get("conversation_id"):
                conversations[group] = actual["conversation_id"]
            row["failure_reason"] = (
                None
                if row["pass"]
                else f"Expected {case['expected']}; observed status={actual.get('status')}, "
                f"intent={actual.get('intent')}, tools={actual.get('tools')}, "
                f"sources={[c.get('document_id') for c in actual.get('citations', [])]}"
            )
            row["unavailable"] = actual.get("status") == "unavailable"
            row["provider_error"] = provider_failed(actual)
            row.pop("conversation_id", None)
            results.append(row)

    directory = ROOT / "evals/results"
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_name = args.run_name or (f"live-{stamp}" if args.mode == "live" else args.mode)
    if run_name == "live" or not re.fullmatch(r"[a-zA-Z0-9_-]+", run_name):
        cli.error("Use a unique run name; the original live artifact is reserved")
    if args.mode == "live" and (directory / f"{run_name}.json").exists():
        cli.error("Live artifact already exists; use a unique run name")
    (directory / f"{run_name}.json").write_text(
        json.dumps(
            {"mode": args.mode, "employee": "E102", "results": results},
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    markdown = table(results, args.mode)
    (directory / f"{run_name}.md").write_text(markdown + "\n", encoding="utf-8")
    passed = sum(row["pass"] for row in results)
    if args.update_readme and args.mode == "live" and not args.case:
        readme = ROOT / "README.md"
        original = readme.read_text(encoding="utf-8")
        label = "Expanded 50-case live run" if args.expanded else "Original 26-case rerun"
        replacement = f"| {label} | **{passed}/{len(results)}** ([saved results](evals/results/{run_name}.md)) |"
        updated, count = re.subn(
            rf"^\| {re.escape(label)} \|.*$", replacement, original, flags=re.M
        )
        if count == 1:
            readme.write_text(updated, encoding="utf-8")
        else:
            print("README status row not found; saved report remains authoritative.")
    print(f"{args.mode}: {passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
