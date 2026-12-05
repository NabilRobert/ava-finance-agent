"""The bot's settings, from the environment or .env. Secrets never have defaults."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BotSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # From @BotFather; Arthur adds it to .env himself.
    telegram_bot_token: str | None = Field(default=None, validation_alias="TELEGRAM_BOT_TOKEN")
    # The only Telegram account that hears about newcomers (D23); never in the repo.
    admin_telegram_id: int | None = Field(default=None, validation_alias="AVA_ADMIN_TELEGRAM_ID")
    ava_url: str = Field(default="http://127.0.0.1:8000", validation_alias="AVA_URL")
    caller_key: str | None = Field(default=None, validation_alias="AVA_CALLER_KEY")
    # The web app's address, for /web's sign-in link (D30): https://<domain> on the server.
    web_url: str = Field(default="http://127.0.0.1:8080", validation_alias="AVA_WEB_URL")
