"""Ava's settings, from the environment or .env. Secrets never have defaults.

The model settings also answer to the shorter names Arthur's .env uses
(SUMOPOD_API_KEY, SUMOPOD_BASE_URL, AI_MODEL); the AVA_ name wins if both are set.
"""

import base64
import hashlib
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ava.plans.start_date import PlansStartOn

MASTER_KEY_BYTES = 32
DEFAULT_WEB_URL = "http://127.0.0.1:8080"  # the web back end on this machine
OPENAI_API_PATH = "/v1"  # OpenAI-compatible clients call <base>/chat/completions


class MissingSecretError(RuntimeError):
    pass


class AvaSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AVA_", env_file=".env", extra="ignore")

    app_database_url: str | None = None
    # The owner's login, for the daily jobs that delete people and purge old rows (D38): Ava's
    # own login can't delete a person. The same login the migrations use.
    owner_database_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("AVA_MIGRATOR_DATABASE_URL", "owner_database_url"),
    )
    # Sealed attachment files, on the disk of the server that runs Ava (D18).
    files_dir: Path = Path("data/files")
    # Every owner Ava deleted, kept apart from the backups so a restore can't undo a
    # deletion (D38, rule 9). Outside files_dir: restoring the files must not overwrite it.
    deletion_list: Path = Path("data/deletion-list/deleted-owners.txt")
    # The secret Ava's front ends (the bot and the web back end) hold (G1).
    caller_key: str | None = None
    # A second secret for the approval routes, held by the web back end only, so the
    # bot's key can't let anyone in (D23). Unset turns the approval routes off.
    admin_key: str | None = None
    # Who the agreement names as responsible for the data, and how to reach them (D35).
    # Server settings, never the repo; unset, Ava refuses to show the agreement.
    operator_name: str | None = None
    operator_contact: str | None = None
    # Wraps every owner's data key; base64 of 32 random bytes (A8).
    master_key: str | None = None
    model_base_url: str = Field(
        default="https://ai.sumopod.com/v1",  # as in Juku's settings
        validation_alias=AliasChoices("AVA_MODEL_BASE_URL", "SUMOPOD_BASE_URL"),
    )
    answer_model: str = Field(
        default="gpt-5.4-mini", validation_alias=AliasChoices("AVA_ANSWER_MODEL", "AI_MODEL")
    )
    # How long the answer model thinks before answering. Minimal measured fastest with no loss
    # on the real runs (D15 addendum): p95 whole answer 12.5 s against 20.2 s at the default.
    # "none" is for local models on Ollama: qwen3.5:4b thinks for about a minute otherwise.
    answer_reasoning_effort: Literal["none", "minimal", "low", "medium", "high"] | None = "minimal"
    model_api_key: str | None = Field(default=None, validation_alias="SUMOPOD_API_KEY")
    # Spent as a daily slice: what's left of the month over the days left (D65, budget.py).
    monthly_budget_usd: float = 10.0
    # The day plans start (D129). Unset, or a day still to come: no plan and no plan limit
    # for anyone, exactly as before plans. So the code can be deployed before launch.
    plans_start_on: PlansStartOn = Field(
        default=None, validation_alias=AliasChoices("AVA_PLANS_START_ON", "PLANS_START_ON")
    )
    # Whether accounts that stay unpaid for 30 days are really deleted (D160): off when unset.
    # Off, they still freeze and are warned, and the admin hears who would have gone.
    unpaid_deletion_on: bool = False
    # The account people pay to (D133), typed on the server by hand: ava/payments/bank.py
    # says when they count as set. Secrets, so no repr, error or log shows them.
    bank_number: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("BANK_NUMBER", "bank_number")
    )
    bank_name: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("BANK_NAME", "bank_name")
    )
    bank_provider: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("BANK_PROVIDER", "bank_provider")
    )
    # The share of answers a model judges after they're sent (D33), under the same cap.
    judge_sample_rate: float = Field(default=0.1, ge=0.0, le=1.0)
    # Where Ava's own loop reaches its tools: mcp-gateway's Ava route, with Ava's
    # gateway key. Unset means the in-process tools (D11).
    tools_url: str | None = None
    gateway_key: str | None = None
    # The Google Sheet (D62): the service account's key file, mounted read-only for Yosan's
    # API alone (docs/deploy.md, Google Sheet). Unset, Yosan runs without the sheet.
    google_sheets_key_file: Path | None = Field(
        default=None,
        validation_alias=AliasChoices("AVA_GOOGLE_SHEETS_KEY_FILE", "GOOGLE_SHEETS_KEY_FILE"),
    )
    # Each theme's template spreadsheet, shared with the service account as Viewer; Yosan
    # copies its two tabs, logo included (design, section 5). One per theme in SheetTheme.
    sheet_template_mot: str | None = None
    sheet_template_dun: str | None = None
    sheet_template_ddo: str | None = None
    sheet_template_ff4: str | None = None
    # Yosan's WhatsApp number, digits only with the country code (D70): "Connect WhatsApp"
    # opens wa.me/<number>. Server settings, never the repo; unset, WhatsApp stays off.
    whatsapp_number: str | None = Field(default=None, pattern=r"^\d{8,15}$")
    # Resend sends the sign-in codes (D86): its key, and the address codes come from, on
    # Yosan's own sending domain ("Yosan <masuk@...>"). Server settings, never the repo;
    # with either unset Ava has no sender and asking for a code answers 503.
    resend_api_key: str | None = Field(default=None, validation_alias="RESEND_API_KEY")
    email_from: str | None = None  # AVA_EMAIL_FROM
    # The web app's address (the bot's /web link reads the same setting, D30), for the code
    # email's "What is Yosan?" link (D96): https://<domain> on the server.
    web_url: str = Field(default=DEFAULT_WEB_URL, validation_alias="AVA_WEB_URL")
    # Whether an email on no account may open one (D94). Off by default and absent from the
    # server's files until WhatsApp is live and the sign-up was tested by hand; the web back
    # end reads the same WEB_SIGNUP_ON, and Ava refuses on its own while it is off.
    web_signup_on: bool = Field(default=False, validation_alias="WEB_SIGNUP_ON")
    # Whether people may send reports and ideas (D98). Off by default until agreement v8,
    # which names them, is live; the web, the bot and WhatsApp read the same REPORTS_ON.
    reports_on: bool = Field(default=False, validation_alias="REPORTS_ON")
    # Whether Japanese is offered (D154): off when unset, as it is switched off, not deleted.
    # Only Ava reads it; Telegram, WhatsApp and the web ask Ava (GET /v1/languages).
    japanese_on: bool = False
    # Whether code answers entries questions it reads into a recipe (D155): off when unset,
    # until the trial on the sealed sets says so. Off, they go to the AI, as before.
    question_recipes_on: bool = False
    # Whether code rules with too many bad signs switch themselves off (D157): off when
    # unset. A rule the operator switched off with `ava rules off` stays off either way.
    rule_watch_on: bool = False
    # The deployed commit, stamped on each report (D98); the deploy sets it.
    app_version: str = Field(default="dev", validation_alias="APP_VERSION", max_length=40)

    @field_validator("model_base_url")
    @classmethod
    def add_api_path(cls, url: str | None) -> str | None:
        """`https://ai.sumopod.com` and `https://ai.sumopod.com/v1` both work."""
        if url is None or urlsplit(url).path.strip("/"):
            return url
        return url.rstrip("/") + OPENAI_API_PATH

    def require(self, value: str | None, name: str) -> str:
        if not value:
            raise MissingSecretError(f"{name} is not set: copy .env.example to .env and fill it in")
        return value

    def master_key_bytes(self) -> bytes:
        key = base64.b64decode(self.require(self.master_key, "AVA_MASTER_KEY"))
        if len(key) != MASTER_KEY_BYTES:
            raise MissingSecretError(
                "AVA_MASTER_KEY must be base64 of 32 bytes: generate one with "
                "`openssl rand -base64 32`"
            )
        return key

    def token_secret(self) -> bytes:
        """The key that signs owner tokens for MCP calls, derived from the master key."""
        return hashlib.sha256(self.master_key_bytes() + b"ava owner tokens").digest()
