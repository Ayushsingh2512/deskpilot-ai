import secrets
from typing import Literal

from itsdangerous import BadData, URLSafeTimedSerializer
from pydantic import BaseModel, Field, ValidationError

from backend.app.config import Settings

COOKIE = "deskpilot_session"
EMPLOYEE_PATTERN = r"^E[0-9]{3}$"


class Identity(BaseModel):
    employee_id: str = Field(pattern=EMPLOYEE_PATTERN)
    session_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    purpose: Literal["session", "read", "write"]


def authenticate(config: Settings, employee_id: str, password: str) -> Identity | None:
    demo = {"E102": config.demo_e102_password, "E117": config.demo_e117_password}
    secret = demo.get(employee_id)
    expected = secret.get_secret_value() if secret else "invalid-demo-account"
    matches = secrets.compare_digest(password.encode(), expected.encode())
    if secret and expected and matches:
        return Identity(
            employee_id=employee_id, session_id=secrets.token_hex(16), purpose="session"
        )
    return None


def issue(
    config: Settings, identity: Identity, purpose: Literal["session", "read", "write"]
) -> str:
    secret = config.session_secret if purpose == "session" else config.mcp_secret
    serializer = URLSafeTimedSerializer(secret.get_secret_value(), salt=f"deskpilot-{purpose}")
    return serializer.dumps(identity.model_copy(update={"purpose": purpose}).model_dump())


def verify(
    config: Settings, token: str, purpose: Literal["session", "read", "write"]
) -> Identity | None:
    secret = config.session_secret if purpose == "session" else config.mcp_secret
    serializer = URLSafeTimedSerializer(secret.get_secret_value(), salt=f"deskpilot-{purpose}")
    try:
        identity = Identity.model_validate(
            serializer.loads(token, max_age=28800 if purpose == "session" else 45)
        )
    except (BadData, ValidationError):
        return None
    return identity if identity.purpose == purpose else None
