# Technical decisions

- Use one PostgreSQL deployment for relational records and vectors. SQL constraints keep seed and ticket updates consistent. pgvector supplies indexed cosine-distance search without a separate service.
- Use SQLAlchemy Core with SQL text and bound values for a small schema. Alembic holds the upgrade and downgrade, and Psycopg handles the transactional role and seed initializer.
- Keep MCP on a separate transport boundary. Discovery and schema validation demonstrate interoperability, while purpose-limited assertions and separate SQL grants constrain employee operations.
- Use a finite LangGraph rather than an open-ended tool loop. It makes combined requests and ticket confirmation easy to trace. Only ambiguous scope and grounded policy wording need a structured model call.
- Keep the browser text-first and wrap recognition and playback behind an adapter. Both channels send a transcript to the same endpoint.
- Keep pending conversation data in bounded single-instance memory for the demo. Tickets and documents are durable. A server restart discards pending drafts.

