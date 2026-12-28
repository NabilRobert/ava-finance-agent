"""Who is writing (D21, D23, D35): Ava's user id for a Telegram account, and the bot's shared state.

Anyone who hasn't accepted the newest agreement sees it before anything else, and
a newcomer is registered only when they accept, so Ava keeps nothing of theirs
before that; they are let in at once (open sign-up), and the admin hears of them
(bot/decisions.py). An approved
person who hasn't answered the first setup (D43) is offered it once per run, beside
the reply to what they wrote.
"""

from dataclasses import dataclass, field

from aiogram.types import Message, User

from ava_client import AvaClient
from bot import replies
from bot.agreement import AgreementPrompt, show_agreement
from bot.known_kinds import KnownKinds
from bot.language import remember_chosen, telegram_language
from bot.newcomer_limit import NewcomerLimit
from bot.proof_memory import ProofMemory
from bot.setup import offer_setup
from bot.waiting_photos import WaitingPhotos

DECLINED = "declined"  # Ava's status for someone blocked, or on the blocked list (D91)


@dataclass
class BotContext:
    client: AvaClient
    admin_telegram_id: int | None
    # Sent with the admin's own taps only (bot/decisions.py); None leaves them refused.
    admin_key: str | None = None
    # Photos waiting for their draft's ✅, by draft id: Telegram's file id, not the photo.
    photos: dict[str, str] = field(default_factory=dict[str, str])
    # A photo whose caption was only an amount, by user id with its wait's draft id, until
    # the amount is named (D112, bot/name_wait_photos.py).
    waiting_photos: WaitingPhotos[str] = field(default_factory=WaitingPhotos[str])
    # Assets (bot/assets.py): a message waiting for "spending or holding?", by a short token,
    # and the holdings a draft may update when several share its name, by draft id.
    waiting_texts: dict[str, str] = field(default_factory=dict[str, str])
    # Photos asked about ("is this the proof?") and albums known to be one (D133).
    proofs: ProofMemory = field(default_factory=ProofMemory)
    assets_open: bool = False  # /aset switches assets on only once they open (BOT_ASSETS_OPEN)
    holding_choices: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    # A draft's own categories as its 🏷️ buttons list them, by draft id (D60).
    category_choices: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    # A holding draft's own kinds as its 🏷️ buttons list them, by draft id, and each
    # person's own kinds as last fetched, to read their names in a message (D61).
    kind_choices: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    own_kinds: dict[str, KnownKinds] = field(default_factory=dict[str, KnownKinds])
    # Where /web's sign-in link and the agreement's full text point (D30, D35).
    web_url: str = "http://127.0.0.1:8080"
    newcomers: NewcomerLimit = field(default_factory=NewcomerLimit)
    # Telegram ids offered the first setup since the bot started, so it isn't offered again
    # with every message; after a restart it is offered once more if still open.
    offered_setup: set[int] = field(default_factory=set[int])


def keep_newest[Value](kept: dict[str, Value], key: str, value: Value, limit: int) -> None:
    """Keeps `value` under `key`, then drops the oldest past `limit`: the bot's kept lists
    (waiting messages, a draft's own categories and kinds, people's kinds) stay bounded.
    A key kept again holds its place, so "oldest" is the first kept."""
    kept[key] = value
    while len(kept) > limit:
        kept.pop(next(iter(kept)))


async def approved_user(who: User, reply_to: Message, context: BotContext) -> str | None:
    """Ava's user id if approved and the agreement accepted; otherwise replies and returns None.

    Asked on every message, so an approval or a new agreement takes effect at once.
    """
    person = await context.client.person(
        who.id, who.full_name, who.username, language=telegram_language(who)
    )
    remember_chosen(who.id, person.chosen_language)
    if person.status == DECLINED:
        return None  # declined by the admin: the bot stays silent
    if person.needs_agreement and not context.newcomers.may_reply(who.id):
        return None  # past the newcomer limit: silent, so the shared reply cap stays free
    if person.needs_agreement:
        # Already in Yosan: a newer version is owed, so they're told what changed.
        prompt = AgreementPrompt(is_renewal=person.user_id is not None)
        await show_agreement(reply_to, who, context.client, context.web_url, prompt)
        return None
    if person.needs_setup and who.id not in context.offered_setup:
        context.offered_setup.add(who.id)
        await offer_setup(reply_to, replies.lines_for(who))
    return person.user_id


async def known_user(who: User, context: BotContext) -> str | None:
    """An approved person's user id even before they accept a new agreement.

    Deleting one's data is the way to withdraw consent (D35), so it must work
    for someone who declined the agreement.
    """
    person = await context.client.person(
        who.id, who.full_name, who.username, language=telegram_language(who)
    )
    remember_chosen(who.id, person.chosen_language)
    return person.user_id if person.status == "approved" else None
