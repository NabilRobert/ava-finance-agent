"""`ava-bot tell-terms` (D106): each Telegram person owed the terms notice hears it once,
WhatsApp is queued first, a network drop is paged past instead of looped on, Telegram saying
to slow down or refusing the bot stops the run with a line saying why, and only one run goes
at a time.

Yosan is faked behind httpx's MockTransport, so the real AvaClient and its routes are used;
like the real one, it keeps a person in the due list until they are marked told and pages
by user id after the last one asked for. Telegram is a fake bot that records each send and
can fail some chats."""

from typing import cast

import click
import httpx
import pytest
import typer
from aiogram import Bot
from aiogram.types import LinkPreviewOptions
from typer.testing import CliRunner

from ava_client import AvaClient
from ava_client.terms_notice import (
    AnotherRunInProgress,
    DueTermsNoticeJson,
    TermsNoticeCountsJson,
)
from bot.app import app
from bot.tell_terms import SECONDS_BETWEEN_SENDS, counts_lines, report_lines, tell_terms

from ..support.telegram_errors import (
    chat_not_found,
    network_drop,
    token_revoked,
    too_many_requests,
)

FAILING_CHAT = 13
PAGE_SIZE = 2  # small, so a run needs more than one page


def _owed(telegram_user_id: int) -> DueTermsNoticeJson:
    return {
        "user_id": f"u{telegram_user_id}",
        "telegram_user_id": telegram_user_id,
        "language": "en",
        "text": f"The terms changed, for {telegram_user_id}: https://yosan.test/terms",
    }


class FakeYosan:
    """The terms-notice routes, answering from a list of who is owed it."""

    def __init__(
        self,
        owed: list[DueTermsNoticeJson],
        is_run_held: bool = False,
        lost_after_told: int | None = None,
    ) -> None:
        self.owed = owed
        self.is_run_held = is_run_held  # another run holds the lock
        self.lost_after_told = lost_after_told  # None: the run keeps the lock to the end
        self.calls: list[str] = []  # each route's path, in the order called
        self.told: list[str] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if path.startswith("/v1/terms-notice/runs"):
            return self._lock(request)
        if path == "/v1/terms-notice/whatsapp-queue":
            return httpx.Response(200, json={"queued": 2})
        if path == "/v1/terms-notice/counts":
            telegram = {"id": 0, "en": len(self.owed), "ja": 0}
            return httpx.Response(200, json={"version": 8, "telegram": telegram, "whatsapp": {}})
        if path == "/v1/terms-notice/due":
            return httpx.Response(200, json={"people": self._page(request)})
        user_id = path.removeprefix("/v1/people/").removesuffix("/terms-notice/told")
        self.told.append(user_id)
        self.owed = [each for each in self.owed if each["user_id"] != user_id]
        return httpx.Response(200, json={"status": "told"})

    def _lock(self, request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            is_lost = self.lost_after_told is not None and len(self.told) >= self.lost_after_told
            if is_lost:
                return httpx.Response(409, json={"detail": "this run no longer holds the lock"})
            return httpx.Response(200, json={"status": "held"})
        if request.method == "DELETE":
            self.is_run_held = False
            return httpx.Response(200, json={"status": "ended"})
        if self.is_run_held:
            return httpx.Response(409, json={"detail": "another run is in progress"})
        self.is_run_held = True
        return httpx.Response(200, json={"run_id": "run-1"})

    def _page(self, request: httpx.Request) -> list[DueTermsNoticeJson]:
        after = request.url.params.get("after")
        by_id = sorted(self.owed, key=lambda each: each["user_id"])
        return [each for each in by_id if after is None or each["user_id"] > after][:PAGE_SIZE]


class FakeTelegram:
    """Records each message; one chat can fail with a given error."""

    def __init__(
        self, error: Exception | None = None, failing_chats: frozenset[int] = frozenset({13})
    ) -> None:
        self.error = error
        self.failing_chats = failing_chats
        self.tried: list[int] = []  # every chat a send went to, failed or not
        self.sent: list[tuple[int, str, dict[str, object]]] = []

    async def send_message(self, chat_id: int, text: str, **options: object) -> None:
        self.tried.append(chat_id)
        if chat_id in self.failing_chats and self.error is not None:
            raise self.error
        self.sent.append((chat_id, text, options))


class FakeSleep:
    def __init__(self) -> None:
        self.waits: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


async def _run(
    yosan: FakeYosan, telegram: FakeTelegram, sleep: FakeSleep | None = None
) -> tuple[int, int, int, int]:
    """(sent, unreachable, later, whatsapp_queued) of one run."""
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(yosan.answer), base_url="http://yosan.test"
    ) as http:
        report = await tell_terms(
            cast(Bot, telegram), AvaClient(http, "caller-key", "telegram"), sleep or FakeSleep()
        )
    return report.sent, report.unreachable, report.later, report.whatsapp_queued


async def test_each_owed_person_gets_their_text_without_a_link_preview_and_is_marked_told() -> None:
    owed = [_owed(chat) for chat in (41, 42, 43)]
    yosan, telegram = FakeYosan(list(owed)), FakeTelegram()
    assert await _run(yosan, telegram) == (3, 0, 0, 2)
    assert [(chat, text) for chat, text, _ in telegram.sent] == [
        (each["telegram_user_id"], each["text"]) for each in owed
    ]
    for _, _, options in telegram.sent:
        assert options == {"link_preview_options": LinkPreviewOptions(is_disabled=True)}
    assert yosan.told == ["u41", "u42", "u43"]


async def test_a_network_drop_is_not_marked_told_and_the_run_goes_on() -> None:
    yosan = FakeYosan([_owed(FAILING_CHAT), _owed(42)])
    telegram = FakeTelegram(network_drop(FAILING_CHAT))
    assert await _run(yosan, telegram) == (1, 0, 1, 2)
    assert yosan.told == ["u42"]
    assert [each["user_id"] for each in yosan.owed] == [f"u{FAILING_CHAT}"]


async def test_a_chat_gone_for_good_is_marked_told_so_no_run_tries_it_again() -> None:
    yosan = FakeYosan([_owed(FAILING_CHAT), _owed(42)])
    telegram = FakeTelegram(chat_not_found(FAILING_CHAT))
    assert await _run(yosan, telegram) == (1, 1, 0, 2)
    assert yosan.told == [f"u{FAILING_CHAT}", "u42"]


async def test_whatsapp_is_queued_before_any_telegram_send() -> None:
    yosan = FakeYosan([_owed(41)])
    await _run(yosan, FakeTelegram())
    assert yosan.calls[:3] == [
        "/v1/terms-notice/runs",
        "/v1/terms-notice/whatsapp-queue",
        "/v1/terms-notice/due",
    ]


async def test_busy_people_filling_a_page_do_not_stop_the_run_reaching_everyone_after() -> None:
    # Bug 119: pages of 2, 8 owed, chats 2 and 4 busy. Pages from the top brought 2 and 4
    # back each time, so chats 5 to 8 were never tried.
    busy = frozenset({2, 4})
    yosan = FakeYosan([_owed(chat) for chat in range(1, 9)])
    telegram = FakeTelegram(network_drop(2), failing_chats=busy)
    assert await _run(yosan, telegram) == (6, 0, 2, 2)
    assert telegram.tried == list(range(1, 9))
    assert sorted(each["user_id"] for each in yosan.owed) == ["u2", "u4"]


async def test_the_report_ends_with_how_many_are_still_owed_it() -> None:
    yosan = FakeYosan([_owed(FAILING_CHAT), _owed(42)])
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(yosan.answer), base_url="http://yosan.test"
    ) as http:
        report = await tell_terms(
            cast(Bot, FakeTelegram(network_drop(FAILING_CHAT))),
            AvaClient(http, "caller-key", "telegram"),
            FakeSleep(),
        )
    assert report_lines(report)[-1] == "still owed: 1"


async def _stopped_run(error: Exception) -> tuple[FakeYosan, FakeTelegram, list[str]]:
    yosan = FakeYosan([_owed(FAILING_CHAT), _owed(42)])
    telegram = FakeTelegram(error)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(yosan.answer), base_url="http://yosan.test"
    ) as http:
        report = await tell_terms(
            cast(Bot, telegram), AvaClient(http, "caller-key", "telegram"), FakeSleep()
        )
    return yosan, telegram, report_lines(report)


async def test_telegram_saying_slow_down_stops_the_run_and_says_so() -> None:
    yosan, telegram, lines = await _stopped_run(too_many_requests(FAILING_CHAT))
    assert (telegram.tried, yosan.told) == ([FAILING_CHAT], [])
    assert any("slow down" in line for line in lines)
    assert lines[-1] == "still owed: 2"


async def test_a_revoked_token_marks_nobody_told_and_stops_the_run_naming_the_token() -> None:
    yosan, telegram, lines = await _stopped_run(token_revoked(FAILING_CHAT))
    assert (telegram.tried, yosan.told) == ([FAILING_CHAT], [])
    assert any("TELEGRAM_BOT_TOKEN" in line for line in lines)


async def test_a_second_run_while_one_holds_the_lock_sends_nothing() -> None:
    yosan, telegram = FakeYosan([_owed(41)], is_run_held=True), FakeTelegram()
    with pytest.raises(AnotherRunInProgress):
        await _run(yosan, telegram)
    assert telegram.tried == []
    assert yosan.calls == ["/v1/terms-notice/runs"]


async def test_a_run_taken_over_mid_page_stops_before_its_next_send() -> None:
    # The run stalled past its lease after telling chat 41; the run that took over starts
    # from the top, so sending to 42 from the page already fetched would reach them twice.
    yosan = FakeYosan([_owed(41), _owed(42)], lost_after_told=1)
    telegram = FakeTelegram()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(yosan.answer), base_url="http://yosan.test"
    ) as http:
        report = await tell_terms(
            cast(Bot, telegram), AvaClient(http, "caller-key", "telegram"), FakeSleep()
        )
    assert telegram.tried == [41]
    assert report.was_taken_over
    assert "stopped early: another run took over" in report_lines(report)


async def test_a_run_gives_the_lock_back_when_it_ends() -> None:
    yosan = FakeYosan([_owed(41)])
    await _run(yosan, FakeTelegram())
    assert not yosan.is_run_held


async def test_the_run_waits_a_second_between_sends_and_not_before_the_first() -> None:
    sleep = FakeSleep()
    await _run(FakeYosan([_owed(chat) for chat in (41, 42, 43)]), FakeTelegram(), sleep)
    assert sleep.waits == [SECONDS_BETWEEN_SENDS, SECONDS_BETWEEN_SENDS]
    assert SECONDS_BETWEEN_SENDS == 1.0


async def test_a_second_run_with_nobody_owed_sends_nothing() -> None:
    yosan, telegram = FakeYosan([_owed(41)]), FakeTelegram()
    await _run(yosan, telegram)
    telegram.sent.clear()
    assert await _run(yosan, telegram) == (0, 0, 0, 2)
    assert telegram.sent == []


def test_the_counts_read_one_line_per_chat_by_language() -> None:
    counts: TermsNoticeCountsJson = {
        "version": 8,
        "telegram": {"id": 12, "en": 3, "ja": 1},
        "whatsapp": {"id": 2, "en": 0, "ja": 0},
    }
    assert counts_lines(counts)[1:] == [
        "telegram: id 12, en 3, ja 1",
        "whatsapp (with their next reply): id 2, en 0, ja 0",
    ]
    assert "v8" in counts_lines(counts)[0]


def test_tell_terms_is_a_command_with_a_dry_run() -> None:
    # The options are read from the command, not its --help text: under GITHUB_ACTIONS
    # Typer forces rich styling, and its codes split "--dry-run" in the printed help.
    assert CliRunner().invoke(app, ["tell-terms", "--help"]).exit_code == 0
    commands = cast(click.Group, typer.main.get_command(app)).commands
    options = [name for param in commands["tell-terms"].params for name in param.opts]
    assert "--dry-run" in options
