import logging
import time
from collections import OrderedDict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.app.auth import COOKIE, Identity, authenticate, issue, verify
from backend.app.config import Settings, settings
from backend.app.contracts import ChatRequest, ChatResponse, EmployeeID, Ticket
from backend.app.conversations import Conversations
from backend.app.db import database
from backend.app.graph import Agent
from backend.app.guardrails import redact
from backend.app.mcp_client import EmployeeTools, ToolUnavailable
from backend.app.providers import Gemini
from backend.app.rag import Policies

logger = logging.getLogger("uvicorn.error")


class Login(BaseModel):
    employee_id: EmployeeID
    password: str = Field(min_length=1, max_length=160)


class Profile(BaseModel):
    employee_id: str
    company: str = "NovaTech Solutions"


class PolicyDocument(BaseModel):
    id: str
    title: str
    version: str
    department: str
    effective_date: str
    body: str


class RequestBoundary:
    def __init__(self, app: ASGIApp, allowed_origins: set[str]) -> None:
        self.app = app
        self.allowed_origins = allowed_origins

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH", "DELETE"):
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        origin = headers.get(b"origin", b"").decode("latin-1")
        if origin and origin not in self.allowed_origins:
            await JSONResponse({"detail": "Request origin is not allowed."}, 403)(
                scope, receive, send
            )
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > 8192:
                await JSONResponse({"detail": "Request is too large."}, 413)(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        delivered = False

        async def buffered() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, buffered, send)


class RateLimit:
    def __init__(self) -> None:
        self.entries: OrderedDict[str, deque[float]] = OrderedDict()

    def check(self, key: str, limit: int, period: int = 60) -> None:
        now = time.monotonic()
        if key not in self.entries and len(self.entries) >= 2048:
            self.entries.popitem(last=False)
        hits = self.entries.setdefault(key, deque())
        self.entries.move_to_end(key)
        while hits and now - hits[0] >= period:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(429, "Too many requests. Please try again shortly.")
        hits.append(now)


def create_app(
    config: Settings, agent: Agent | None = None, employee_tools: EmployeeTools | None = None
) -> FastAPI:
    db = database(config.database_url)
    provider = Gemini(config)
    tools = employee_tools or EmployeeTools(config)
    workflow = agent or Agent(Policies(db, provider, config), provider, tools)
    memory = Conversations()
    rate = RateLimit()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await provider.close()
        await db.dispose()

    app = FastAPI(title="DeskPilot AI", version="0.1.0", lifespan=lifespan)
    origins = {origin.strip() for origin in config.allowed_origins.split(",") if origin.strip()}
    app.add_middleware(RequestBoundary, allowed_origins=origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(origins),
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"detail": "Invalid request. Check the required fields and length."}, 422
        )

    def current_user(request: Request) -> Identity:
        signed = request.cookies.get(COOKIE, "")
        identity = verify(config, signed, "session")
        if not identity:
            raise HTTPException(401, "Sign in to DeskPilot AI.")
        return identity

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        try:
            async with db.connect() as conn:
                await conn.execute(text("SELECT 1 FROM policy_documents LIMIT 1"))
        except SQLAlchemyError:
            raise HTTPException(503, "Database unavailable.") from None
        return {"status": "ready"}

    @app.post("/api/login")
    async def login(payload: Login, request: Request, response: Response) -> Profile:
        rate.check(f"login:{request.client.host if request.client else 'unknown'}", 12)
        identity = authenticate(config, payload.employee_id, payload.password)
        if identity is None:
            raise HTTPException(401, "Employee ID or password is incorrect.")
        response.set_cookie(
            COOKIE,
            issue(config, identity, "session"),
            max_age=28800,
            httponly=True,
            secure=config.secure_cookie,
            samesite="strict",
            path="/api",
        )
        response.headers["Cache-Control"] = "no-store"
        return Profile(employee_id=identity.employee_id)

    @app.post("/api/logout", status_code=204)
    async def logout(request: Request) -> Response:
        identity = verify(config, request.cookies.get(COOKIE, ""), "session")
        if identity:
            memory.clear_session(identity.employee_id, identity.session_id)
        response = Response(status_code=204)
        response.delete_cookie(
            COOKIE, path="/api", secure=config.secure_cookie, httponly=True, samesite="strict"
        )
        return response

    @app.get("/api/me")
    async def me(
        identity: Annotated[Identity, Depends(current_user)], response: Response
    ) -> Profile:
        response.headers["Cache-Control"] = "no-store"
        return Profile(employee_id=identity.employee_id)

    @app.post("/api/chat")
    async def chat(
        payload: ChatRequest,
        identity: Annotated[Identity, Depends(current_user)],
        response: Response,
    ) -> ChatResponse:
        rate.check(f"chat:{identity.employee_id}", 45)
        conversation_id = payload.conversation_id or uuid4().hex
        try:
            conversation = memory.get(identity.employee_id, identity.session_id, conversation_id)
        except OverflowError:
            raise HTTPException(503, "Too many active conversations. Try again shortly.") from None
        async with conversation.lock:
            start = time.perf_counter()
            try:
                result = await workflow.answer(
                    {
                        "question": payload.question,
                        "identity": identity,
                        "conversation_id": conversation_id,
                        "memory": conversation,
                        "channel": payload.channel,
                        "ticket_draft": payload.ticket_draft,
                        "draft_id": payload.draft_id,
                    }
                )
            except Exception as exc:
                logger.error("chat_failed error_type=%s", type(exc).__name__)
                raise HTTPException(503, "The helpdesk is temporarily unavailable.") from None
            logger.info(
                "chat_complete status=%s channel=%s duration_ms=%d",
                result.status,
                payload.channel,
                (time.perf_counter() - start) * 1000,
            )
        response.headers["Cache-Control"] = "no-store"
        return result

    @app.get("/api/tickets")
    async def tickets(
        identity: Annotated[Identity, Depends(current_user)],
        response: Response,
    ) -> list[Ticket]:
        rate.check(f"tickets:{identity.employee_id}", 30)
        try:
            data = await tools.call(identity, "list_my_tickets", {})
            result = [Ticket.model_validate(item) for item in data["tickets"]]
        except (ToolUnavailable, KeyError, TypeError, ValidationError):
            raise HTTPException(503, "Ticket records are temporarily unavailable.") from None
        response.headers["Cache-Control"] = "no-store"
        return result

    @app.get("/api/policies")
    async def policy_library(
        _identity: Annotated[Identity, Depends(current_user)],
    ) -> list[PolicyDocument]:
        try:
            async with db.connect() as conn:
                result = await conn.execute(
                    text("""
                    SELECT id, title, version, department, effective_date, body
                    FROM policy_documents ORDER BY department, title
                """)
                )
                return [
                    PolicyDocument(
                        id=row.id,
                        title=redact(row.title),
                        version=redact(row.version),
                        department=row.department,
                        effective_date=row.effective_date.isoformat(),
                        body=redact(row.body),
                    )
                    for row in result
                ]
        except SQLAlchemyError:
            raise HTTPException(503, "Database unavailable. Please try again.") from None

    return app


app = create_app(settings())
