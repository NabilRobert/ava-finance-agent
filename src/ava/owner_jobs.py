"""The daily jobs that run with the owner's login (D38, rules 7 and 8): `ava purge` and
`ava purge-deletions`, plus `ava deletions-reapply` after a restore. Run the daily two
from cron or a systemd timer (docs/deploy.md).

After each deletion run the deletion list is brought up to date (src/ava/deletion_list.py),
so the backup job copies a list that already has today's deletions.

Each deletion sends the admin one Telegram alert, through the pipeline's alert sender
(src/pipeline/alerts.py): a tag from the owner's id and how many still wait, never who
they were. Without TELEGRAM_BOT_TOKEN and AVA_ADMIN_TELEGRAM_ID the alert is logged.
"""

import math
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import create_async_engine

from ava.deletion import MAX_DELETIONS_PER_DAY, DeletionRun, purge_due_deletions
from ava.deletion_list import ReapplyPlan, export_deleted, plan_reapply, reapply_deleted
from ava.file_store import FileStore
from ava.metadata.records import Owner
from ava.retention import PurgeResult, purge_expired
from ava.settings import AvaSettings
from pipeline.alerts import Alerts, alerts_from
from pipeline.settings import Settings as PipelineSettings

TAG_LENGTH = 6  # as on the admin dashboard: tells deletions apart without naming anyone


def deletion_alert(owner: Owner, still_due: int) -> str:
    kind = "a person" if owner.kind == "user" else "a business"
    text = f"🗑 Yosan deleted {kind} ({owner.owner_id.hex[:TAG_LENGTH]}) after the grace period."
    if still_due:
        text += f" {still_due} more wait for tomorrow (cap: {MAX_DELETIONS_PER_DAY} a day)."
    if still_due > MAX_DELETIONS_PER_DAY:
        days = math.ceil(still_due / MAX_DELETIONS_PER_DAY)
        text += (
            f" The last waits {days} days, which can break the 14-day promise:"
            " raise MAX_DELETIONS_PER_DAY for a day."
        )
    return text


def _owner_url(settings: AvaSettings) -> str:
    return settings.require(settings.owner_database_url, "AVA_MIGRATOR_DATABASE_URL")


async def run_deletions(settings: AvaSettings, alerts: Alerts | None = None) -> DeletionRun:
    sender = alerts or alerts_from(PipelineSettings())

    def alert(owner: Owner, still_due: int) -> None:
        sender.send(deletion_alert(owner, still_due))

    engine = create_async_engine(_owner_url(settings))
    try:
        files = FileStore(settings.files_dir)
        return await purge_due_deletions(engine, datetime.now(UTC), files, alert)
    finally:
        # Even after a failure: every deletion that committed goes on the list.
        await export_deleted(engine, settings.deletion_list)
        await engine.dispose()


async def run_purge(settings: AvaSettings) -> PurgeResult:
    engine = create_async_engine(_owner_url(settings))
    try:
        return await purge_expired(engine, datetime.now(UTC))
    finally:
        await engine.dispose()


async def run_reapply(settings: AvaSettings, is_confirmed: bool) -> tuple[ReapplyPlan, int]:
    """The plan, and how many it deleted again: none unless confirmed."""
    engine = create_async_engine(_owner_url(settings))
    try:
        plan = await plan_reapply(engine, settings.deletion_list)
        if not is_confirmed:
            return plan, 0
        return plan, await reapply_deleted(engine, plan, FileStore(settings.files_dir))
    finally:
        await engine.dispose()
