from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

EmployeeID = Annotated[str, StringConstraints(pattern=r"^E[0-9]{3}$")]
TicketID = Annotated[str, StringConstraints(pattern=r"^IT-[0-9]{4,18}$")]
Category = Literal["VPN", "Hardware", "Account", "General"]
Channel = Literal["text", "voice"]
Status = Literal[
    "answered", "blocked", "denied", "out_of_scope", "unknown", "clarify", "pending", "unavailable"
]


class Balance(BaseModel):
    leave_type: str
    entitlement: int
    used: int
    remaining: int


class LeaveRecord(BaseModel):
    leave_type: str
    start_date: date
    end_date: date
    status: str


class Department(BaseModel):
    department: str


class Manager(BaseModel):
    designation: str
    department: str


class Asset(BaseModel):
    asset_tag: str
    kind: str
    model: str


class Ticket(BaseModel):
    ticket_id: str
    category: Category
    title: str
    description: str
    priority: str
    status: str
    created_at: datetime
    updated_at: datetime


class TicketReceipt(BaseModel):
    ticket_id: str


class Draft(BaseModel):
    category: Category
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=600)


class Chunk(BaseModel):
    id: str
    title: str
    section: str
    version: str
    content: str


class Citation(BaseModel):
    chunk_id: str
    title: str
    section: str
    version: str
    excerpt: str
    document_id: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1600)
    conversation_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    channel: Channel = "text"
    ticket_draft: Draft | None = None
    draft_id: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    status: Status
    activity: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    intent: str
    tools: list[str] = Field(default_factory=list)
    ticket_offer: bool = False
    ticket_draft: Draft | None = None
    draft_id: str | None = None
    employee_record: bool = False
