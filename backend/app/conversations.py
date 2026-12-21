import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from uuid import UUID

from backend.app.contracts import Draft


@dataclass
class PendingTicket:
    draft: Draft
    request_id: UUID
    expires: float
    attempted: bool = False


@dataclass
class Conversation:
    touched: float
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    leave_topic: str | None = None
    issue: str = ""
    pending: PendingTicket | None = None
    last_ticket: str | None = None


class Conversations:
    def __init__(self, max_entries: int = 512, ttl: int = 3600) -> None:
        self.max_entries = max_entries
        self.ttl = ttl
        self.items: OrderedDict[tuple[str, str, str], Conversation] = OrderedDict()

    def get(self, employee: str, session: str, conversation: str) -> Conversation:
        key = (employee, session, conversation)
        now = time.monotonic()
        existing = self.items.get(key)
        if existing and (existing.lock.locked() or now - existing.touched <= self.ttl):
            existing.touched = now
            self.items.move_to_end(key)
            return existing
        if len(self.items) >= self.max_entries and key not in self.items:
            victim = next((k for k, v in self.items.items() if not v.lock.locked()), None)
            if victim is None:
                raise OverflowError("Conversation capacity reached.")
            del self.items[victim]
        entry = Conversation(touched=now)
        self.items[key] = entry
        self.items.move_to_end(key)
        return entry

    def clear_session(self, employee: str, session: str) -> None:
        for key in list(self.items):
            if key[:2] == (employee, session):
                del self.items[key]
