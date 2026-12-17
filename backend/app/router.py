import re
from typing import Any, Literal

from pydantic import BaseModel

Route = Literal["policy", "employee", "combined", "draft", "confirm", "cancel", "finish"]

CONFIRM = re.compile(
    r"(?:yes[, ]+)?(?:create it|confirm ticket|create the ticket|submit ticket)[.!]?", re.I
)
CANCEL = re.compile(r"(?:no[, ]+)?(?:cancel(?: ticket| it)?|discard(?: ticket| it)?)[.!]?", re.I)
TICKET_REQUEST = re.compile(
    r"\b(?:create|open|raise|file|submit)\s+(?:me\s+)?(?:an?\s+)?(?:it\s+)?(?:support\s+)?ticket\b",
    re.I,
)
OUTSIDE = re.compile(
    r"^(?:who won\b|tell me a joke\b|recommend (?:some )?stocks\b|write (?:me )?(?:an? )?"
    r"(?:python|java(?:script)?|college|sorting)|what(?:'s| is) the weather\b)",
    re.I,
)
POLICY = re.compile(
    r"\b(?:policy|policies|carry(?:ing)? (?:them |those |\d+ days )?forward|"
    r"roll(?:ing)? over|parental leave|sick leave|annual leave|time off|holiday|benefits?|"
    r"password|vpn|work from home|remote(?:ly| work)?|onboard(?:ing)?|offboard(?:ing)?|"
    r"business travel|reimburse\w*|equipment|mfa|multi.factor|security|phishing|"
    r"employee exit|sick day|attendance|resign|support|laptop|computer|wifi|wi.fi|printer)\b",
    re.I,
)
TICKET_ID = re.compile(r"\bIT-[0-9]{4,18}\b", re.I)
BALANCE = re.compile(
    r"\bleave balance\b|\b(?:how many|balance|remaining|left)\b.{0,70}\b(?:leave|days?)\b"
    r"|\bleave\b.{0,45}\b(?:left|remaining|balance|do i have)\b",
    re.I,
)
SELF_RECORD = re.compile(r"\b(?:i|my|me|e[0-9]{3})\b", re.I)
POLICY_COMBINATION = re.compile(
    r"\b(?:carry\w*.{0,32}forward|roll\w* over|policy|rules?|maximum)\b", re.I
)
ISSUE = re.compile(
    r"\b(?:doesn.t work|stopped|fails?|broken|error|not working|can.t|unable)\b", re.I
)
TOPIC = re.compile(r"\b(?:vpn|laptop|computer|password|mfa|access|account|printer|wi.fi)\b", re.I)


class Scope(BaseModel):
    decision: Literal["policy", "out_of_scope", "clarify", "unsafe"]


def employee_tool(question: str) -> tuple[str, dict[str, Any]] | None:
    q = question.lower()
    if "ticket" in q:
        if "status" in q or TICKET_ID.search(q):
            match = TICKET_ID.search(q)
            return "get_ticket_status", {"ticket_id": match[0].upper()} if match else {}
        if re.search(r"\b(?:list|show|history|view)\b.{0,30}\btickets?\b|\bmy tickets\b", q):
            return "list_my_tickets", {}
    if re.search(r"\bleave (?:history|requests)\b", q) and SELF_RECORD.search(q):
        return "get_leave_history", {}
    if BALANCE.search(q) and SELF_RECORD.search(q):
        # A supplied amount is enough for a normal policy question.
        explicit_amount = re.search(
            r"\bhow many\b|\b(?:check|show|what is) my\b.{0,25}\bbalance\b", q
        )
        policy_only = POLICY_COMBINATION.search(q) or re.search(r"\bi have \d+\b", q)
        if explicit_amount or not policy_only:
            return "get_leave_balance", {"leave_type": "sick" if "sick" in q else "annual"}
    if re.search(r"\b(?:laptop|assets?|equipment)\b", q) and (
        "assigned to me" in q or re.search(r"\bmy (?:assigned )?(?:assets|equipment)\b", q)
    ):
        return "get_assigned_assets", {}
    if re.search(r"\b(?:my department|department am i|department do i)\b", q):
        return "get_employee_department", {}
    if re.search(r"\b(?:who is my manager|my manager.s (?:role|department|designation))\b", q):
        return "get_manager", {}
    return None
