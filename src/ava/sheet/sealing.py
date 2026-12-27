"""The sheet's id, sealed with the person's data key (design, section 4): the operator can't
open anyone's sheet, and deleting the person's key makes the id unreadable in Ava (a
backup keeps the key until it expires within 7 days, D121). The same envelope as receipts
(src/ava/crypto.py), bound to the person, so a sealed id can't be moved onto someone else's
row.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.crypto import NONCE_BYTES, Sealed, open_sealed, owner_data_key, seal
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

CONTEXT_PREFIX = b"ava sheet id "


def _context(user_id: uuid.UUID) -> bytes:
    return CONTEXT_PREFIX + user_id.bytes


async def seal_sheet_id(
    connection: AsyncConnection, master_key: bytes, user_id: uuid.UUID, sheet_id: str
) -> bytes:
    key = await owner_data_key(connection, master_key, Owner(kind=OwnerKind.USER, owner_id=user_id))
    sealed = seal(key, sheet_id.encode(), _context(user_id))
    return sealed.nonce + sealed.ciphertext


async def open_sheet_id(
    connection: AsyncConnection, master_key: bytes, user_id: uuid.UUID, stored: bytes
) -> str:
    key = await owner_data_key(connection, master_key, Owner(kind=OwnerKind.USER, owner_id=user_id))
    sealed = Sealed(stored[:NONCE_BYTES], stored[NONCE_BYTES:])
    return open_sealed(key, sealed, _context(user_id)).decode()
