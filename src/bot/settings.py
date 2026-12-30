"""The bot's settings, from the environment or .env. Secrets never have defaults."""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from ava.plans.start_date import PlansStartOn
from ava.support_email import SupportEmail
from bot.reply_limit import REPLIES_PER_CHAT_SECOND, REPLIES_PER_SECOND


class BotSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # From @BotFather; Arthur adds it to .env himself.
    telegram_bot_token: str | None = Field(default=None, validation_alias="TELEGRAM_BOT_TOKEN")
    # The only Telegram account that hears about newcomers (D23); never in the repo.
    admin_telegram_id: int | None = Field(default=None, validation_alias="AVA_ADMIN_TELEGRAM_ID")
    # Ava's admin key, used only for the admin's own taps: Block, and deciding a new
    # business (bot/decisions.py). Without it those buttons answer that it's missing.
    admin_key: str | None = Field(default=None, validation_alias="AVA_ADMIN_KEY")
    ava_url: str = Field(default="http://127.0.0.1:8000", validation_alias="AVA_URL")
    caller_key: str | None = Field(default=None, validation_alias="AVA_CALLER_KEY")
    # The web app's address, for /web's sign-in link (D30): https://<domain> on the server.
    web_url: str = Field(default="http://127.0.0.1:8080", validation_alias="AVA_WEB_URL")
    # Whether /aset lets people switch assets on (D51). Off until slice A3 ships the web
    # side, so assets open on Telegram and the web together (the assets slice plan).
    assets_open: bool = Field(default=False, validation_alias="BOT_ASSETS_OPEN")
    # Whether /lapor sends reports and ideas (D98); Ava, the web and WhatsApp read the same
    # REPORTS_ON. Off until agreement v8, which names reports, is live.
    reports_on: bool = Field(default=False, validation_alias="REPORTS_ON")
    # The email help and a few replies end with, from the agreement's contact (support_email.py).
    support_email: SupportEmail = Field(default=None, validation_alias="AVA_OPERATOR_CONTACT")
    # The day plans start (D129), the same line Ava and the web read. Set, a newcomer hears the
    # price before agreeing (D160), even while the day is still ahead.
    plans_start_on: PlansStartOn = Field(
        default=None, validation_alias=AliasChoices("AVA_PLANS_START_ON", "PLANS_START_ON")
    )
    # The reply cap (D67, reply_limit.py): in total and in one chat, per second.
    replies_per_second: int = Field(
        default=REPLIES_PER_SECOND, gt=0, validation_alias="BOT_REPLIES_PER_SECOND"
    )
    replies_per_chat_second: int = Field(
        default=REPLIES_PER_CHAT_SECOND, gt=0, validation_alias="BOT_REPLIES_PER_CHAT_SECOND"
    )
