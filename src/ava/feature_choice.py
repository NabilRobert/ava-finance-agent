"""Recording a person's choice for an opt-in feature (D49, D51): one `feature_choices` row
per choice, never changed, with the notice version they saw and where they chose. The
newest row is the setting (`worth_store.is_switched_on`).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import feature_choices
from ava.metadata.vocabulary import AgreementChannel, Feature


@dataclass(frozen=True)
class Choice:
    feature: Feature
    is_on: bool
    notice_version: int
    channel: AgreementChannel


async def save_choice(
    connection: AsyncConnection, user_id: uuid.UUID, choice: Choice, now: datetime
) -> None:
    await connection.execute(
        feature_choices.insert().values(
            choice_id=uuid.uuid4(),
            user_id=user_id,
            feature=choice.feature,
            is_on=choice.is_on,
            notice_version=choice.notice_version,
            channel=choice.channel,
            chosen_at=now,
        )
    )
