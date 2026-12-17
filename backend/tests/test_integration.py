import os
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import text

from backend.app.auth import authenticate, issue
from backend.app.config import ROOT, Settings
from backend.app.db import database
from backend.app.mcp_client import EmployeeTools, ToolUnavailable
from backend.app.rag import Policies, load_policy

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("DESKPILOT_INTEGRATION") != "1",
        reason="Set DESKPILOT_INTEGRATION=1 with the dedicated Compose test stack",
    ),
]


@pytest.fixture
def config():
    return Settings(
        _env_file=None,
        mcp_url=os.environ.get("DESKPILOT_TEST_MCP_URL", "http://127.0.0.1:58014/mcp"),
        admin_database_url="postgresql+psycopg://desk_owner:local-owner-change-me@127.0.0.1:55414/deskpilot",
        database_url="postgresql+psycopg://desk_policy:local-policy-change-me@127.0.0.1:55414/deskpilot",
    )


async def test_backend_api_retrieves_seeded_e102_balance():
    api_url = os.environ.get("DESKPILOT_TEST_API_URL", "http://127.0.0.1:8014")
    async with httpx.AsyncClient(base_url=api_url, timeout=45) as client:
        login = await client.post(
            "/api/login", json={"employee_id": "E102", "password": "NovaDemo102!"}
        )
        assert login.status_code == 200
        reply = await client.post(
            "/api/chat", json={"question": "How many leave days does E102 have left?"}
        )
        assert reply.status_code == 200, reply.text
        result = reply.json()
        assert result["status"] == "answered"
        assert result["tools"] == ["get_leave_balance"]
        assert "8 annual leave days remaining" in result["answer"]


async def test_mcp_catalog_contracts_and_unauthorized_read(config):
    async with httpx.AsyncClient(trust_env=False) as http:
        async with streamable_http_client(config.mcp_url, http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                assert len(tools) == 8
                assert all(tool.outputSchema and tool.inputSchema for tool in tools)
                result = await session.call_tool("get_leave_balance", {})
                assert result.isError
    identity = authenticate(config, "E102", "NovaDemo102!")
    assert identity
    client = EmployeeTools(config)
    with pytest.raises(ToolUnavailable):
        await client.call(identity, "get_leave_balance", {"employee_id": "E117"})
    with pytest.raises(ToolUnavailable):
        await client.call(identity, "get_leave_balance", {"employee_id": "bad"})


async def test_ticket_idempotency_and_permission_boundaries(config):
    employee = authenticate(config, "E102", "NovaDemo102!")
    other = authenticate(config, "E117", "NovaDemo117!")
    assert employee and other
    payload = {
        "draft": {
            "category": "VPN",
            "title": "Integration test VPN issue",
            "description": "A synthetic VPN problem for the integration test.",
        },
        "request_id": str(uuid4()),
    }
    client = EmployeeTools(config)
    token = issue(config, employee, "read")
    async with httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token}"}, trust_env=False
    ) as http:
        async with streamable_http_client(config.mcp_url, http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                assert (await session.call_tool("create_ticket", payload)).isError
    try:
        first = await client.call(employee, "create_ticket", payload, confirmed=True)
        second = await client.call(employee, "create_ticket", payload, confirmed=True)
        assert first == second
        owned = await client.call(employee, "get_ticket_status", first)
        cross = await client.call(other, "get_ticket_status", first)
        assert owned["ticket"]["ticket_id"] == first["ticket_id"]
        assert cross["ticket"] is None
    finally:
        admin = database(config.admin_database_url)
        async with admin.begin() as conn:
            await conn.execute(
                text("DELETE FROM tickets WHERE request_id=:req"), {"req": payload["request_id"]}
            )
        await admin.dispose()


class TestEmbeddings:
    """Deterministic vectors for the pgvector integration test only."""

    __test__ = False

    async def embed(self, content: list[str], *, title: str | None = None) -> list[list[float]]:
        return [
            [float("carry" in item.lower()), float("carry" not in item.lower()), *([0.0] * 766)]
            for item in content
        ]


async def test_pgvector_ingestion_search_permissions_and_reingestion(config):
    admin = database(config.admin_database_url)
    readonly = database(config.database_url)
    isolated = config.model_copy(update={"gemini_embedding_model": "deterministic-test"})
    document = replace(
        load_policy(ROOT / "data/policies/HR-01.md"), id=f"HR-TEST-{uuid4().hex[:12]}"
    )
    ingestion = Policies(admin, TestEmbeddings(), isolated)
    search = Policies(readonly, TestEmbeddings(), isolated)
    try:
        assert await ingestion.ingest(document, index=True) == 3
        assert await ingestion.ingest(document, index=True) == 0
        hits = await search.search("Can I carry leave forward?")
        assert len(hits) == 1
        assert hits[0].section == "3.1 Carry-forward"
        assert "five" in hits[0].content
        modified = replace(document, content_hash="b" * 64, version="test-2")
        assert await ingestion.ingest(modified, index=True) == 3
        assert (await search.search("carry"))[0].version == "test-2"
        async with readonly.connect() as conn:
            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege(current_user, 'policy_chunks', 'INSERT')")
                )
                is False
            )
            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege(current_user, 'employees', 'SELECT')")
                )
                is False
            )
    finally:
        async with admin.begin() as conn:
            await conn.execute(
                text("DELETE FROM policy_documents WHERE id=:id"), {"id": document.id}
            )
        await admin.dispose()
        await readonly.dispose()
