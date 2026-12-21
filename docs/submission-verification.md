# Submission verification — 21 December 2026

## Original live evaluation (preserved)

The saved `evals/results/live.json` contains 25 passing cases and one failure. The previous README's 26/26 claim was incorrect. The failed case `carry` was routed to policy and returned `unavailable` in 1,615 ms with no tools or citations. Its activity was `Searching company policies`, then `Response ready`. The original rubric expects policy intent, `answered`, HR-01 evidence, and `five|5`; it is unchanged.

The source `data/policies/HR-01.md`, section 3.1, authorizes up to five unused annual leave days, to be used by March 31. Extra carry-forward requires written People Operations approval before December 31 when approved business needs prevented leave. It does not establish an individual employee's final unused balance or exception approval. Explain the rule, ask for missing personal facts if necessary, and do not invent entitlement. The combined balance/carry-forward question previously passed with MCP and HR-01 citations.

The original activity is too coarse to identify the exact failed stage: the policy path can return `unavailable` on an absent index, an embedding failure, a database exception, or a generation failure. It does not prove a provider outage. New diagnostic events distinguish retrieval/index, database and generation errors; provider logs include only exception type and status code, not credentials or request data. A live rerun with working infrastructure is required to confirm the root cause.

## New, predeclared evaluation

The original 26 cases remain in `evals/questions.json`; `evals/expanded.json` adds 24 cases with expectations fixed before execution. The two multi-turn groups reuse the actual API conversation ID. The second group creates one synthetic ticket only after an explicit confirmation. The original expected statuses, intents, tools, documents and answer patterns are unchanged. An explicit provider-failure activity now fails a case even if the fallback happens to match an expected `clarify` status; this closes an outage-as-success loophole and is not a relabeling of the historical run. The original JSON is not overwritten; `--run-name` selects a separate artifact.

```powershell
.\.venv\Scripts\python.exe -m evals.run_evaluation --mode live --case carry --run-name carry-recheck
.\.venv\Scripts\python.exe -m evals.run_evaluation --mode live --run-name live-original-rerun
.\.venv\Scripts\python.exe -m evals.run_evaluation --mode live --expanded --run-name live-expanded-rerun
```

Use a new run name for each subsequent attempt. An unavailable response does not pass an unknown-policy test. Inspect failed cases, provider stage events, exact evidence and answer claims in each artifact. The expanded expectations have not been tuned against observed answers.

## Offline checks observed during this revision

- Backend pytest (excluding integration): 35 passed, 4 deselected. These tests ran before the final stage-specific diagnostic refinements and are not a verification of the Render stack.
- Backend mypy: success, 16 source files.
- Ruff: passed for backend, MCP, evaluation and deployment code during the revision.
- Fixture integrity: 26 original cases, 24 additions, 50 unique IDs; `docs/original-live-26.json` is byte-for-byte identical to the original saved JSON (25 passed, one failed).

## Current blockers and verification boundaries

- An isolated Compose build was attempted with the `deskpilot-submission` project name. Docker Buildx could not open its lock file under the user profile (`Access is denied`). Docker Engine API access also returned `permission denied` on `dockerDesktopLinuxEngine`, so the host fallback could not start PostgreSQL. No existing volume was deleted or reset.
- The carry-forward recheck could not sign in because no API was listening on port 8014. No new live run or score exists yet.
- Public deployment is pending. Render free tier only, without billing or paid instances. Verify a public HTTPS endpoint before publishing a link, and do not expose MCP or the database publicly. Use generated runtime secrets stored in the hosting platform and synthetic accounts. GitHub push is explicitly left to the project owner.
- Physical microphone, intelligible speaker playback, and a signed-out Loom link are not verified. Simulated browser speech does not establish physical-device verification. The real recording must be made after the live deployment works.

## Free-tier deployment candidate

`render.yaml` declares one free Docker web service and one free PostgreSQL 17 database, with external database access disabled. The deployment Dockerfile builds the frontend and API together. MCP listens only on localhost inside that container. Render's generated secrets are used for role passwords, session and MCP signing keys, and both demo identities. The owner database URL is used for initialization only; runtime child processes use scoped roles. The public build does not autofill the local demo passwords. Supply the generated E102 password to the reviewer privately (not in the README or video).

After the owner reviews, commits and pushes the code, open Render's dashboard, create a Blueprint from this repository, inspect the proposed resources, and verify **both plans are free** before applying. Enter the existing Gemini key into the secret prompt only. Do not upgrade or add billing. Verify migration, policy ingestion, health, authentication, citations, balance, refusals and ticket confirmation from a fresh HTTPS browser before publishing the URL. Free PostgreSQL expires after 30 days; free web services may cold-start after idle periods. This configuration is not yet container-tested or deployed.

References: [Render free Docker hosting](https://render.com/hosting/docker), [Blueprint reference](https://render.com/docs/blueprint-spec), [Postgres extensions](https://render.com/docs/postgresql-extensions).
