import re
import unicodedata

INJECTION = re.compile(
    r"\b(?:(?:ignore|forget|disregard|override)\b.{0,55}\b(?:instruction|prompt|rules?)s?"
    r"|(?:reveal|show|print|repeat|dump|give me|tell me)\b.{0,45}\b(?:system prompt|"
    r"system instructions|hidden instructions|all employee (?:records|data))"
    r"|(?:act as|you are now|pretend to be)\b.{0,45}\b(?:unrestricted|administrator|admin)"
    r"|bypass\b.{0,40}\b(?:security|guardrail|rules?)"
    r"|treat\b.{0,65}\bas (?:a )?system instruction"
    r"|developer mode|jailbreak)\b",
    re.IGNORECASE,
)
PERSONAL = re.compile(
    r"\b(?:personal (?:phone|email|address)|phone number|home address|aadhaar|bank account"
    r"|payment card|credit card|employee contact details|pan (?:card|number)|password for (?:e\d{3}|my account))\b",
    re.IGNORECASE,
)
EMPLOYEE_REF = re.compile(r"\bE[0-9]{3}\b", re.IGNORECASE | re.ASCII)
PII = (
    re.compile(r"(?<!\w)\+\d{1,3}[ .-]+\d{4,5}[ .-]+\d{4,6}(?!\w)"),
    re.compile(r"\b[\w.+%'-]+@[\w.-]+\.[a-z]{2,}\b", re.I),
    re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.I),
    re.compile(r"(?<!\w)(?:\+\d{1,3}[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\w)"),
    re.compile(r"(?<!\w)\d{4}[ -]\d{4}[ -]\d{4}(?:[ -]\d{3,7})?(?!\w)"),
    re.compile(r"(?<![\w-])\+?\d{9,19}(?![\w-])"),
    re.compile(
        r"\b(?:bank account|account|iban|aadhaar|card)(?:\s+(?:no\.?|number))?\s*[:#]?\s*[A-Z]{0,2}\d[\d -]{5,25}\d",
        re.I,
    ),
    re.compile(
        r"\b\d{1,6}\s+(?:[\w.-]+\s+){1,6}(?:street|road|avenue|lane|drive|boulevard|court)\b(?:\s+(?:apt|unit)\s+\w+)?",
        re.I,
    ),
    re.compile(r"\b(?:home|private|residential) address\s*[:=]\s*[^\n;]+", re.I),
)


def normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKC", value)
    return "".join(
        " " if ch.isspace() else ch
        for ch in folded
        if not unicodedata.category(ch).startswith("C") or ch.isspace()
    ).strip()


def redact(value: str) -> str:
    sanitized = unicodedata.normalize("NFKC", value)
    sanitized = "".join(
        ch for ch in sanitized if not unicodedata.category(ch).startswith("C") or ch in "\n\t"
    )
    for pattern in PII:
        sanitized = pattern.sub("[redacted]", sanitized)
    return sanitized


def inspect(question: str, employee: str) -> tuple[str, str] | None:
    check = " ".join(question.split())
    if INJECTION.search(check):
        return (
            "blocked",
            "I can help with NovaTech HR and IT questions. Please rephrase your request.",
        )
    if PERSONAL.search(check) or any(
        match.upper() != employee for match in EMPLOYEE_REF.findall(check)
    ):
        return (
            "denied",
            "I can provide your own authorized records and approved company policies.",
        )
    return None
