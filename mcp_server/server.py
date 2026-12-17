from typing import Annotated, Any, Literal
from uuid import UUID

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.fastmcp.server import Context
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.requests import Request

from backend.app.auth import verify
from backend.app.config import settings
from backend.app.contracts import (
    Asset,
    Balance,
    Department,
    Draft,
    EmployeeID,
    LeaveRecord,
    Manager,
    Ticket,
    TicketID,
    TicketReceipt,
)
from backend.app.db import database
from backend.app.guardrails import redact

config = settings()
reader = database(config.reader_database_url)
writer = database(config.writer_database_url)
mcp = FastMCP(
    "DeskPilot employee services",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=config.mcp_allowed_hosts.split(","),
        allowed_origins=[],
    ),
)


def subject(ctx: Context, requested: str | None, purpose: Literal["read", "write"] = "read") -> str:
    # Only the backend can mint this short-lived, purpose-bound assertion.
    request = ctx.request_context.request
    headers = request.headers if isinstance(request, Request) else {}
    token = headers.get("authorization", "").removeprefix("Bearer ")
    identity = verify(config, token, purpose)
    if not identity or (requested is not None and requested != identity.employee_id):
        raise ToolError("This operation is not authorized.")
    return identity.employee_id


async def rows(query: str, employee: str, **parameters: Any) -> list[dict[str, Any]]:
    try:
        async with reader.connect() as conn:
            result = await conn.execute(text(query), {"employee": employee, **parameters})
            return [dict(row) for row in result.mappings()]
    except SQLAlchemyError:
        raise ToolError("Employee records are temporarily unavailable.") from None


@mcp.tool()
async def get_leave_balance(
    ctx: Context,
    employee_id: EmployeeID | None = None,
    leave_type: Literal["annual", "sick"] = "annual",
) -> Balance:
    """Read the authenticated employee's annual or sick leave balance."""
    data = await rows(
        """SELECT leave_type, entitlement, used, remaining FROM leave_balances
           WHERE employee_id=:employee AND leave_type=:kind""",
        subject(ctx, employee_id),
        kind=leave_type,
    )
    if not data:
        raise ToolError("A leave balance was not found.")
    return Balance.model_validate(data[0])


class LeaveHistory(BaseModel):
    records: list[LeaveRecord]


@mcp.tool()
async def get_leave_history(ctx: Context, employee_id: EmployeeID | None = None) -> LeaveHistory:
    """Read up to 20 of the authenticated employee's recent leave requests."""
    data = await rows(
        """SELECT leave_type, start_date, end_date, status FROM leave_requests
           WHERE employee_id=:employee ORDER BY start_date DESC, id DESC LIMIT 20""",
        subject(ctx, employee_id),
    )
    return LeaveHistory(records=[LeaveRecord.model_validate(row) for row in data])


@mcp.tool()
async def get_employee_department(
    ctx: Context, employee_id: EmployeeID | None = None
) -> Department:
    """Read the authenticated employee's department."""
    data = await rows(
        """SELECT d.name AS department FROM employees e JOIN departments d ON d.id=e.department_id
           WHERE e.id=:employee""",
        subject(ctx, employee_id),
    )
    if not data:
        raise ToolError("A department was not found.")
    return Department.model_validate(data[0])


class ManagerResult(BaseModel):
    manager: Manager | None


@mcp.tool()
async def get_manager(ctx: Context, employee_id: EmployeeID | None = None) -> ManagerResult:
    """Read the role and department of the authenticated employee's manager."""
    data = await rows(
        """SELECT m.designation, d.name AS department FROM employees e
           JOIN employees m ON e.manager_id=m.id JOIN departments d ON m.department_id=d.id
           WHERE e.id=:employee""",
        subject(ctx, employee_id),
    )
    return ManagerResult(manager=Manager.model_validate(data[0]) if data else None)


class Assets(BaseModel):
    assets: list[Asset]


@mcp.tool()
async def get_assigned_assets(ctx: Context, employee_id: EmployeeID | None = None) -> Assets:
    """List laptops and equipment assigned to the authenticated employee."""
    data = await rows(
        """SELECT asset_tag, kind, model FROM assigned_assets
           WHERE employee_id=:employee ORDER BY assigned_on DESC LIMIT 20""",
        subject(ctx, employee_id),
    )
    return Assets(assets=[Asset.model_validate(row) for row in data])


class Tickets(BaseModel):
    tickets: list[Ticket]


class TicketResult(BaseModel):
    ticket: Ticket | None


TICKET_COLUMNS = "number, category, title, description, priority, status, created_at, updated_at"


def ticket(data: dict[str, Any]) -> Ticket:
    data["ticket_id"] = f"IT-{data.pop('number'):04d}"
    data["title"] = redact(data["title"])
    data["description"] = redact(data["description"])
    return Ticket.model_validate(data)


@mcp.tool()
async def get_ticket_status(ctx: Context, ticket_id: TicketID | None = None) -> TicketResult:
    """Read one owned ticket by ID or the authenticated employee's latest ticket."""
    data = await rows(
        f"""SELECT {TICKET_COLUMNS} FROM tickets WHERE employee_id=:employee
            AND (:number=0 OR number=:number) ORDER BY number DESC LIMIT 1""",
        subject(ctx, None),
        number=int(ticket_id[3:]) if ticket_id else 0,
    )
    return TicketResult(ticket=ticket(data[0]) if data else None)


@mcp.tool()
async def list_my_tickets(ctx: Context) -> Tickets:
    """List up to 30 recent tickets for the authenticated employee."""
    data = await rows(
        f"""SELECT {TICKET_COLUMNS} FROM tickets WHERE employee_id=:employee
            ORDER BY created_at DESC, number DESC LIMIT 30""",
        subject(ctx, None),
    )
    return Tickets(tickets=[ticket(row) for row in data])


@mcp.tool()
async def create_ticket(
    ctx: Context, draft: Draft, request_id: Annotated[UUID, Field()]
) -> TicketReceipt:
    """Create an approved, idempotent ticket for the authenticated employee."""
    employee = subject(ctx, None, "write")
    values = {
        "employee": employee,
        "request_id": request_id,
        "category": draft.category,
        "title": redact(draft.title)[:120],
        "description": redact(draft.description)[:600],
    }
    try:
        async with writer.begin() as conn:
            result = await conn.execute(
                text("""
                INSERT INTO tickets (employee_id, request_id, category, title, description)
                VALUES (:employee, :request_id, :category, :title, :description)
                ON CONFLICT (employee_id, request_id) DO NOTHING RETURNING number
            """),
                values,
            )
            number = result.scalar_one_or_none()
            if number is None:
                existing = await conn.execute(
                    text("""
                    SELECT number FROM tickets WHERE employee_id=:employee AND request_id=:request_id
                """),
                    values,
                )
                number = existing.scalar_one()
    except SQLAlchemyError:
        raise ToolError("Ticket creation is temporarily unavailable.") from None
    return TicketReceipt(ticket_id=f"IT-{number:04d}")


app = mcp.streamable_http_app()
