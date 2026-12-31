"""The daily jobs that run with the owner's login (D38, rules 7 and 8): `ava purge` (which
also sends the budget alerts, budget_alerts.py) and `ava purge-deletions`, plus
`ava deletions-reapply` after a restore. Run the daily two
from cron or a systemd timer (docs/deploy.md).

After each deletion run the deletion list is brought up to date (src/ava/deletion/restore_list.py),
so the backup job copies a list that already has today's deletions.

Each deletion sends the admin one Telegram alert, through the pipeline's alert sender
(src/pipeline/alerts.py): a tag from the owner's id and how many still wait, never who
they were. Without TELEGRAM_BOT_TOKEN and AVA_ADMIN_TELEGRAM_ID the alert is logged.
"""

import math
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncEngine

from ava.bell.retention import forget_old_deliveries, forget_old_notices
from ava.database.engines import make_engine
from ava.deletion.after_restore import postpone_waiting_deletions
from ava.deletion.blocked_list import blocked_list_key
from ava.deletion.one_run import only_deletions_run
from ava.deletion.owners import (
    MAX_DELETIONS_PER_DAY,
    DeletionLists,
    DeletionRun,
    purge_due_deletions,
)
from ava.deletion.restore_list import ReapplyPlan, export_deleted, plan_reapply, reapply_deleted
from ava.deletion.retention import PurgeResult, purge_expired
from ava.deletion.unpaid_job import UnpaidJob, UnpaidSwitches, delete_unpaid_accounts
from ava.entries.file_store import FileStore
from ava.entries.shared_words import rebuild_shared_words
from ava.holdings.deletion import purge_due_holdings
from ava.limits.budget_alerts import budget_alerts
from ava.metadata.records import Owner
from ava.payments.kept_payments import forget_old_records
from ava.payments.proof_files import purge_proofs
from ava.plans.free_month_list import FreeMonthList, free_month_list_key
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


def holdings_alert(user_id: uuid.UUID, still_due: int) -> str:
    """Deleting someone's holdings (D57), without saying whose: the same tag as people get."""
    tag = user_id.hex[:TAG_LENGTH]
    text = f"🗑 Yosan deleted the holdings of a person ({tag}), as they asked."
    if still_due:
        text += f" {still_due} more wait for tomorrow (at most {MAX_DELETIONS_PER_DAY} a day)."
    return text


def missing_key_alert(waiting: int) -> str:
    """Blocked people kept past their deletion day (bug 76): deleting them unlisted would
    let them sign up again, so they wait for the key."""
    return (
        f"⚠️ Yosan kept {waiting} blocked account(s) due for deletion: the deletions job has"
        " no AVA_MASTER_KEY for the blocked list. Add it to the job's .env; they go next run."
    )


def _blocked_key(settings: AvaSettings) -> bytes | None:
    """The blocked list's key (D91), when the master key is set. Without it the purge
    keeps any blocked person due, deletes everyone else, and the admin is told."""
    if not settings.master_key:
        return None
    return blocked_list_key(settings.master_key_bytes())


def _deletion_lists(settings: AvaSettings) -> DeletionLists:
    return DeletionLists(_blocked_key(settings), _free_month_list(settings))


def _free_month_list(settings: AvaSettings) -> FreeMonthList | None:
    """The free-month list (D160), with the master key. Without it the deleted keep no
    fingerprint, so they could have a second free month: the same key the blocked list needs."""
    if not settings.master_key:
        return None
    key = free_month_list_key(settings.master_key_bytes())
    return FreeMonthList(key, settings.plans_start_on)


async def run_deletions(settings: AvaSettings, alerts: Alerts | None = None) -> DeletionRun:
    """The day's deletions, one run at a time (one_run.py)."""
    sender = alerts or alerts_from(PipelineSettings())
    engine = make_engine(_owner_url(settings))
    try:
        async with only_deletions_run(engine):
            try:
                return await _delete_everyone_due(engine, settings, sender)
            finally:
                # Even after a failure: every deletion that committed goes on the list.
                await export_deleted(engine, settings.deletion_list)
    finally:
        await engine.dispose()


async def _delete_everyone_due(
    engine: AsyncEngine, settings: AvaSettings, sender: Alerts
) -> DeletionRun:
    """People past their grace first, then holdings (D57), within one cap of 2 a day; then
    the accounts that stayed unpaid (D160), within a cap of their own."""

    def alert(owner: Owner, still_due: int) -> None:
        sender.send(deletion_alert(owner, still_due))

    def alert_holdings(user_id: uuid.UUID, still_due: int) -> None:
        sender.send(holdings_alert(user_id, still_due))

    files = FileStore(settings.files_dir)
    now = datetime.now(UTC)
    lists = _deletion_lists(settings)
    run = await purge_due_deletions(engine, now, files, alert, lists)
    if run.waiting_for_key:
        sender.send(missing_key_alert(run.waiting_for_key))
    holdings_deleted = await purge_due_holdings(engine, now, alert_holdings)
    switches = UnpaidSwitches(settings.plans_start_on, settings.unpaid_deletion_on)
    unpaid = await delete_unpaid_accounts(
        UnpaidJob(engine, now, files, switches, sender.send, lists)
    )
    return replace(
        run,
        holdings_deleted=len(holdings_deleted),
        unpaid_deleted=unpaid.deleted,
        unpaid_waiting=unpaid.waiting,
    )


@dataclass(frozen=True)
class PurgeRun:
    """What one nightly purge removed."""

    rows: PurgeResult
    proof_files: int  # payment proofs past their year, and files no row claims (D133)
    bell_notices: int  # the bell's old notices (D142, bell/retention.py)
    payment_records: int  # of deleted people, ten years after the approval (D145)
    announcement_deliveries: int  # chat deliveries of announcements over a year old


async def run_purge(settings: AvaSettings, alerts: Alerts | None = None) -> PurgeRun:
    """Drops what was needed only for a while, payment proofs with their files too, rebuilds
    the shared category words (D81), then sends any budget alert (D65)."""
    sender = alerts or alerts_from(PipelineSettings())
    engine = make_engine(_owner_url(settings))
    try:
        now = datetime.now(UTC)
        rows = await purge_expired(engine, now)
        proof_files = await purge_proofs(engine, FileStore(settings.files_dir), now)
        async with engine.begin() as connection:
            bell_notices = await forget_old_notices(connection, now)
            payment_records = await forget_old_records(connection, now)
            deliveries = await forget_old_deliveries(connection, now)
            await rebuild_shared_words(connection, now)
        async with engine.connect() as connection:
            for text in await budget_alerts(connection, settings.monthly_budget_usd, now):
                sender.send(text)
        return PurgeRun(rows, proof_files, bell_notices, payment_records, deliveries)
    finally:
        await engine.dispose()


@dataclass(frozen=True)
class ReapplyRun:
    """What `ava deletions-reapply` found and did: only the plan unless confirmed."""

    plan: ReapplyPlan
    deleted: int = 0
    postponed: int = 0  # deletions that wait, moved to the full grace from now (bug 295)


async def run_reapply(settings: AvaSettings, is_confirmed: bool) -> ReapplyRun:
    engine = make_engine(_owner_url(settings))
    try:
        plan = await plan_reapply(engine, settings.deletion_list)
        if not is_confirmed:
            return ReapplyRun(plan)
        postponed = await postpone_waiting_deletions(engine, plan, datetime.now(UTC))
        files = FileStore(settings.files_dir)
        deleted = await reapply_deleted(engine, plan, files, _deletion_lists(settings))
        return ReapplyRun(plan, deleted, postponed)
    finally:
        await engine.dispose()
