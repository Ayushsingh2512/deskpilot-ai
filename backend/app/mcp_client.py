import asyncio
import logging
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from backend.app.auth import Identity, issue
from backend.app.config import Settings

logger = logging.getLogger("uvicorn.error")

READ_TOOLS = frozenset(
    {
        "get_leave_balance",
        "get_leave_history",
        "get_employee_department",
        "get_manager",
        "get_assigned_assets",
        "get_ticket_status",
        "list_my_tickets",
    }
)


class ToolUnavailable(Exception):
    pass


class EmployeeTools:
    def __init__(self, config: Settings) -> None:
        self.config = config

    async def call(
        self,
        identity: Identity,
        name: str,
        arguments: dict[str, Any],
        *,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        writing = name == "create_ticket" and confirmed
        if name not in READ_TOOLS and not writing:
            raise ToolUnavailable("Tool is not enabled for this operation.")
        token = issue(self.config, identity, "write" if writing else "read")
        try:
            async with (
                asyncio.timeout(30),
                httpx.AsyncClient(
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=22,
                    trust_env=False,
                ) as http,
            ):
                async with streamable_http_client(self.config.mcp_url, http_client=http) as streams:
                    async with ClientSession(streams[0], streams[1]) as session:
                        await session.initialize()
                        discovered = await session.list_tools()
                        tool = next((tool for tool in discovered.tools if tool.name == name), None)
                        result = None
                        if tool is not None and tool.outputSchema is not None:
                            result = await session.call_tool(name, arguments)
        except Exception as exc:
            logger.warning(
                "employee_tool_transport_failed tool=%s error_type=%s", name, type(exc).__name__
            )
            raise ToolUnavailable("Employee service is temporarily unavailable.") from None
        if result is None or result.isError or result.structuredContent is None:
            logger.warning("employee_tool_rejected tool=%s", name)
            raise ToolUnavailable("Employee tool could not complete the request.")
        return result.structuredContent
