"""Ava's settings, from the environment or .env. Secrets never have defaults."""

import base64
import hashlib

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

MASTER_KEY_BYTES = 32


class MissingSecretError(RuntimeError):
    pass


class AvaSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AVA_", env_file=".env", extra="ignore")

    app_database_url: str | None = None
    # The secret only Project 9 holds (G1).
    caller_key: str | None = None
    # Wraps every owner's data key; base64 of 32 random bytes (A8).
    master_key: str | None = None
    model_base_url: str = "https://ai.sumopod.com/v1"  # as in Juku's settings
    answer_model: str = "gpt-5-mini"
    embedding_model: str = "bge-m3"
    model_api_key: str | None = Field(default=None, validation_alias="SUMOPOD_API_KEY")
    spend_cap_usd: float = 3.0

    def require(self, value: str | None, name: str) -> str:
        if not value:
            raise MissingSecretError(f"{name} is not set: copy .env.example to .env and fill it in")
        return value

    def master_key_bytes(self) -> bytes:
        key = base64.b64decode(self.require(self.master_key, "AVA_MASTER_KEY"))
        if len(key) != MASTER_KEY_BYTES:
            raise MissingSecretError(
                "AVA_MASTER_KEY must be base64 of 32 bytes: generate one with "
                '`python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`'
            )
        return key

    def token_secret(self) -> bytes:
        """The key that signs owner tokens for MCP calls, derived from the master key."""
        return hashlib.sha256(self.master_key_bytes() + b"ava owner tokens").digest()
