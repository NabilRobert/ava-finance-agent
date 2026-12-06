"""The daily jobs that run with the owner's login (D38, rules 7 and 8): `ava purge` and
`ava purge-deletions`. Run them from cron or a systemd timer (docs/deploy.md).

Each deletion sends the admin one Telegram alert, through the pipeline's alert sender
(src/pipeline/alerts.py): a tag from the owner's id and how many still wait, never who
they were. Without TELEGRAM_BOT_TOKEN and AVA_ADMIN_TELEGRAM_ID the alert is logged.
"""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import create_async_engine

from ava.deletion import DeletionRun, purge_due_deletions
from ava.file_store import FileStore
from ava.metadata.records import Owner
from ava.retention import PurgeResult, purge_expired
from ava.settings import AvaSettings
from pipeline.alerts import Alerts, alerts_from
from pipeline.settings import Settings as PipelineSettings

TAG_LENGTH = 6  # as on the admin dashboard: tells deletions apart without naming anyone


def deletion_alert(owner: Owner, still_due: int) -> str:
    kind = "a person" if owner.kind == "user" else "a business"
    waiting = f" {still_due} more wait for tomorrow (cap: 2 a day)." if still_due else ""
    return (
        f"🗑 Ava deleted {kind} ({owner.owner_id.hex[:TAG_LENGTH]}) after the grace period.{waiting}"
    )


def _owner_url(settings: AvaSettings) -> str:
    return settings.require(settings.owner_database_url, "AVA_MIGRATOR_DATABASE_URL")


async def run_deletions(settings: AvaSettings, alerts: Alerts | None = None) -> DeletionRun:
    engine = create_async_engine(_owner_url(settings))
    try:
        run = await purge_due_deletions(engine, datetime.now(UTC), FileStore(settings.files_dir))
    finally:
        await engine.dispose()
    sender = alerts or alerts_from(PipelineSettings())
    for owner in run.deleted:
        sender.send(deletion_alert(owner, run.still_due))
    return run


async def run_purge(settings: AvaSettings) -> PurgeResult:
    engine = create_async_engine(_owner_url(settings))
    try:
        return await purge_expired(engine, datetime.now(UTC))
    finally:
        await engine.dispose()
