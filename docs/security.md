# Security

Sign-in checks two configured fictional credentials and issues a purpose-bound, timed signed cookie. The employee ID in API or model input never establishes identity. The browser cookie is HTTP-only and SameSite Strict. The backend separately signs 45-second MCP assertions. Ticket writes require a write-purpose assertion that the graph issues only after confirmation. Every MCP employee query scopes rows to the authenticated subject. Tool arguments may narrow this scope. A caller cannot widen it.

The browser API role can read the policy tables. The MCP reader has read access to the fields its tools use. The ticket writer can insert only approved ticket fields and can read the columns needed for idempotency. The initializer owns migration and ingestion privileges. MCP and PostgreSQL have no host ports in the standard Compose project.

Input is length-limited and normalized. Known instruction overrides and unauthorized personal-data requests are blocked before a tool call. Ambiguous questions may use structured scope classification. That classifier can choose a policy route or a refusal. It cannot select a tool or authorize a write. Retrieved chunks are treated as untrusted evidence. Employee records are rendered from tool outputs without passing them to Gemini. Text and exports use a final pattern-based redaction layer. Logs carry status, duration and channel, with no question bodies, session tokens or tool payloads.

This is single-instance demo security. Signed browser cookies can remain valid until expiry if stolen. Rate limits, conversation memory and logout cleanup are process-local. Rotate the example secrets, enable HTTPS and Secure cookies, move identity to OIDC and add server-side revocation before real use. A multi-instance setup needs shared limits and conversation storage. Rules and structured classification can miss novel or indirect injections. Redaction targets common formats and does not guarantee removal of all identifying text. A valid quote can coexist with an unsupported generated claim. Evaluate both behaviors with representative data before using real documents.

Gemini receives sanitized policy questions and retrieved policy text. Browser recognition may send audio to the browser's speech provider. Do not use real employee information in this demonstration.

