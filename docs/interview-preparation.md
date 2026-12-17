# Interview preparation

## Why LangGraph?

A chat turn has a small number of distinct actions with different permissions. A typed state records the route, evidence, allowlisted tool calls and result. Explicit edges let me test combined requests and confirmation without asking a model to choose every action. There are no cycles and each turn can call one employee tool. A recursion limit catches future graph mistakes.

## Why MCP?

Ordinary function calling lets a model suggest arguments to an application-local function. MCP is a client-server protocol with initialization, tool discovery, schemas and standardized result messages. In this app the backend connects to a separately running FastMCP service over HTTP and calls a discovered tool. MCP is transport and contract. The service still needs authentication and authorization.

## What are embeddings and vector search?

An embedding model encodes text as a vector of numbers. Related queries and passages should point in similar directions. pgvector orders stored passages by cosine distance to a query embedding. Splitting by policy section preserves meaningful context and a reference that a user can verify. A distance cutoff removes weak matches. Documents and queries must use a compatible embedding model and formatting.

## What makes an answer grounded?

The generation call receives a sanitized question and only the selected policy chunks. It returns an answer plus evidence. The backend rejects fabricated chunk IDs or quotations that do not occur verbatim in the returned chunk. It builds source cards directly from stored metadata. Exact quotes help readers verify the answer but do not establish logical entailment.

## How are tools and employee data protected?

The demo sign-in binds an employee to a signed session. The API derives a short-lived MCP assertion from that identity. MCP validates its intended purpose and scopes every employee query to the subject. Structured outputs return a narrow set of fields. Read and write privileges use different database roles. The model has no access to raw SQL, signatures, or employee records. The guardrails block common override and exfiltration patterns, and the service boundaries limit consequences if a rule misses an attack.

## How is voice equivalent to text?

The browser converts speech to an editable transcript. Voice and typing send the same request shape to the same chat endpoint. The channel affects presentation and telemetry. The frontend synthesizes only the final sanitized API response.

## What happens when the ticket is retried?

The server creates and stores a draft UUID before asking for confirmation. A confirmed write sends the same UUID on retries. PostgreSQL enforces uniqueness for the employee and request UUID. Concurrent attempts can produce one row. A repeat reads the existing ticket number after the conflict. The app keeps a failed draft long enough for explicit retry.

## How would you scale it?

Use OIDC, HTTPS, shared session and rate-limit storage, and centralized logging with retention controls. Persist pending actions in PostgreSQL or Redis and expire them explicitly. Run ingestion as its own job with bounded parallelism and monitor model timeouts, citation quality, query latency and authorization denials. The dense vector and structured generation approach keeps the demo simple. A larger corpus could benefit from hybrid keyword search, reranking and more systematic evaluation.

