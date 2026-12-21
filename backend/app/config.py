from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = (
        "postgresql+psycopg://desk_policy:local-policy-change-me@localhost:5432/deskpilot"
    )
    admin_database_url: str = (
        "postgresql+psycopg://desk_owner:local-owner-change-me@localhost:5432/deskpilot"
    )
    reader_database_url: str = (
        "postgresql+psycopg://desk_reader:local-reader-change-me@localhost:5432/deskpilot"
    )
    writer_database_url: str = (
        "postgresql+psycopg://desk_writer:local-writer-change-me@localhost:5432/deskpilot"
    )
    policy_db_password: SecretStr = SecretStr("local-policy-change-me")
    reader_db_password: SecretStr = SecretStr("local-reader-change-me")
    writer_db_password: SecretStr = SecretStr("local-writer-change-me")
    mcp_url: str = "http://localhost:8001/mcp"
    mcp_allowed_hosts: str = "localhost:*,127.0.0.1:*,mcp-server:*"
    session_secret: SecretStr = SecretStr("local-session-signing-key-replace-before-sharing")
    mcp_secret: SecretStr = SecretStr("local-mcp-signing-key-replace-before-sharing")
    demo_e102_password: SecretStr = SecretStr("NovaDemo102!")
    demo_e117_password: SecretStr = SecretStr("NovaDemo117!")
    secure_cookie: bool = False
    deployment_mode: bool = False
    allowed_origins: str = (
        "http://localhost:5174,http://127.0.0.1:5174,http://localhost:8014,http://127.0.0.1:8014"
    )
    gemini_api_key: SecretStr = SecretStr("")
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-2"
    chunk_words: Annotated[int, Field(ge=20, le=800)] = 180
    chunk_overlap: Annotated[int, Field(ge=0, le=300)] = 30
    retrieval_max_distance: Annotated[float, Field(gt=0, lt=2)] = 0.45

    @model_validator(mode="after")
    def check_limits(self) -> "Settings":
        if self.chunk_overlap >= self.chunk_words:
            raise ValueError("Chunk overlap must be smaller than the chunk size")
        if self.deployment_mode:
            if not self.secure_cookie:
                raise ValueError("Deployment requires secure cookies")
            signing_keys = [
                self.session_secret.get_secret_value(),
                self.mcp_secret.get_secret_value(),
            ]
            passwords = [
                self.policy_db_password.get_secret_value(),
                self.reader_db_password.get_secret_value(),
                self.writer_db_password.get_secret_value(),
                self.demo_e102_password.get_secret_value(),
                self.demo_e117_password.get_secret_value(),
            ]
            if any(len(key) < 32 or key.startswith("local-") for key in signing_keys):
                raise ValueError("Deployment requires generated signing keys")
            if any(
                len(password) < 16 or password.startswith(("local-", "NovaDemo", "replace-"))
                for password in passwords
            ):
                raise ValueError("Deployment requires generated passwords")
            if len(set(signing_keys + passwords)) != len(signing_keys + passwords):
                raise ValueError("Deployment secrets must be distinct")
            if any(
                not origin.strip().startswith("https://")
                for origin in self.allowed_origins.split(",")
            ):
                raise ValueError("Deployment origins must be HTTPS")
        return self


@lru_cache
def settings() -> Settings:
    return Settings()
