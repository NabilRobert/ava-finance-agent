"""A Telegram on the blocked list (D91) without blocking and purging someone first: the row
the purge would keep, for tests of the checks that read the list."""

import base64
from datetime import date

from sqlalchemy import insert

from ava.content.blocked_tables import blocked_fingerprints
from ava.deletion.blocked_list import Identifier, IdentifierKind, blocked_list_key, fingerprint
from tests.conftest import Databases
from tests.support.ava_client import MASTER_KEY


async def list_telegram_as_blocked(databases: Databases, telegram_user_id: int) -> None:
    key = blocked_list_key(base64.b64decode(MASTER_KEY))
    telegram = Identifier(IdentifierKind.TELEGRAM, str(telegram_user_id))
    row = {
        "fingerprint": fingerprint(key, telegram),
        "identifier_kind": telegram.kind.value,
        "listed_on": date.today(),
    }
    async with databases.owner.begin() as connection:
        await connection.execute(insert(blocked_fingerprints).values(row))
