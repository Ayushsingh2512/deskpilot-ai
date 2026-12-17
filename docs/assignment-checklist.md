# Assignment checklist

| Phase | Deliverable | Evidence |
|---|---|---|
| 0 | Workspace, toolchain, architecture and versioned project configuration | Architecture and roadmap, dependency lockfiles |
| 1 | FastAPI, demo identity, PostgreSQL and Alembic, 20 synthetic records | Seed script, schema migration, integration suite |
| 2 | Official MCP server, discovery, authorized employee tools and write permissions | Wire-level pytest tests |
| 3 | Twelve policies, Gemini embedding, pgvector ingestion and citations | Unit and pgvector tests, live Gemini evaluation pending |
| 4–5 | Typed LangGraph routes, state isolation, input and output guards | Agent pytest suite |
| 6 | Ticket drafting, confirmation and idempotent MCP persistence | Unit and protocol integration tests |
| 7–8 | Workspace, policy and ticket views, Web Speech adapters | Frontend tests, browser hardware verification tracked in README |
| 9–10 | CI, evaluation dataset, README and demo materials | Local results and verification status in README |

A code artifact in this table identifies where to verify a capability. See the README for checks actually executed and any external dependency still pending.

## Local verification

- The PostgreSQL seed contained 20 employees and 12 policies. E102 had eight remaining annual leave days.
- All 32 offline backend tests, four PostgreSQL/MCP integration tests, and five frontend interaction tests passed. The 15-question no-key evaluation used the running API and regenerated the README table.
- The browser showed E102’s balance and exercised the policy library, ticket details and speech controls. Real speech recognition and audible output remain pending.
- Gemini policy answers need an API key. Both Compose configurations validated locally. The end-to-end image build remains pending after local Docker build-session failures.

