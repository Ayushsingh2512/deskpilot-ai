# Architecture

The browser submits typed and transcribed requests to FastAPI. A bounded LangGraph routes each turn. Policy reads use pgvector, and employee reads and ticket creation use a separate internal MCP service. A one-shot initializer owns migrations, seeding and ingestion. The runtime API role can read policy data. The MCP service uses separate reader and ticket-insert credentials.

```mermaid
flowchart LR
  Browser -->|Same-origin API| FastAPI
  FastAPI --> LangGraph
  LangGraph -->|Embedding and grounded draft| Gemini
  LangGraph -->|Policy retrieval| Postgres[(PostgreSQL and pgvector)]
  LangGraph -->|Streamable HTTP| MCP
  MCP -->|Employee-scoped SQL| Postgres
  Initializer -->|Migrate, seed and ingest| Postgres
```

