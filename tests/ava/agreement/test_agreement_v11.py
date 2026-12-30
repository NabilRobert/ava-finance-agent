"""Agreement v11 (D139, D160): Yosan is a paid service with a free month, and it
keeps new kinds of data: a username, payments and proofs of transfer, and a payment's record
after the account is deleted. So everyone accepts again, unlike v6 to v10."""

import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION, REQUIRED_VERSION, TEXTS_DIR, Language
from ava.agreement.acceptance import record_acceptance
from ava.content.agreement_tables import agreement_acceptances
from ava.entries.shared_words import MIN_PEOPLE
from ava.metadata.vocabulary import AgreementChannel
from ava.plans.catalog import MONEY_BACK_WORKING_DAYS, PAYMENT_CHECK_WORKING_DAYS
from ava.plans.reminders import ENDS_SOON_DAYS
from ava.plans.unpaid import FROZEN_FOR, GRACE_DAYS
from ava.signin.email_terms import NOTICE_VERSION
from bot.agreement_points import FINGERPRINT_POINT, UNPAID_POINT
from bot.tell_terms import counts_lines
from whatsapp.sign_up_lines import ID

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.whatsapp_fixtures import new_lid
from ...support.whatsapp_people import TELEGRAM_ID, ready_person
from ...support.whatsapp_talk import talk

PUBLISHED = 11
PEOPLE_NAMED_IN_V11 = 3  # who must agree on a word before everyone gets it (D81)
EMAIL_CLAUSE_VERSION = 3  # v11's email clause: payment news and the plan's reminders
LANGUAGES: list[Language] = ["id", "en", "ja"]
# What v10 said that paid plans make untrue: the free trial, the email's only uses, that the
# admin page never shows a photo or file, and that the operator never sees a phone number.
NO_LONGER_TRUE: dict[Language, tuple[str, ...]] = {
    "id": (
        "uji coba gratis",
        "dipakai hanya untuk mengirim kode masuk",
        "tidak pernah menampilkan foto atau berkas Anda",
        "Pengelola tidak pernah melihat nomor Anda.",
    ),
    "en": (
        "free test version",
        "used only to send you",
        "It never shows your photos or files.",
        "The operator never sees your number.",
    ),
    "ja": (
        "無料のテスト版",
        "送るためだけに使い",
        "。写真とファイルが表示されることはありません",
        "。運営者が番号を見ることはありません",
    ),
}
# What v11 must say in each language, in the order of the approved text.
NEW_PASSAGES: dict[Language, tuple[str, ...]] = {
    "id": (
        "Yosan adalah layanan berbayar. Bulan pertama gratis",
        "tetap bisa memakai Yosan tanpa membayar",
        "Akun dibuka lagi begitu pembayaran Anda disetujui.",
        "Satu pengingat terakhir dikirim 7 hari sebelum penghapusan.",
        "agar bulan gratis hanya bisa dipakai sekali",
        "### Paket berbayar",
        "Pembayaran tidak diterima lewat Telegram.",
        "tidak diperpanjang otomatis",
        "bulan penuh yang belum terpakai dikembalikan",
        "Berikan nomor itu langsung kepada pengelola, bukan lewat Yosan.",
        "**Username Yosan Anda**",
        "bukan seluruh pertanyaan, sampai Anda menghapus akun",
        "Jika paling sedikit tiga orang memberi arti yang sama",
        "tanpa nama, jumlah, tanggal, atau isi lainnya",
        "Jika paling sedikit tiga orang memakai pola yang sama",
        "dihapus satu tahun setelah pembayarannya diputuskan",
        "**Nomor kontak Anda, jika Anda mendaftar paket berbayar.**",
        "kecuali jika Anda memberikannya sebagai nomor kontak untuk paket berbayar",
        "kabar tentang pembayaran Anda, dan pengingat sebelum dan saat masa pakai Anda berakhir",
        "Satu-satunya pengecualian adalah bukti transfer",
        "username dan nama Anda, tanggal, jumlah, lama paket, kode",
        "dihapus setelah 10 tahun",
    ),
    "en": (
        "Yosan is a paid service. The first month is free",
        "can keep using Yosan without paying",
        "The account opens again as soon as your payment is approved.",
        "One last reminder is sent 7 days before the deletion.",
        "so the free month can only be used once",
        "### Paid plans",
        "Payment isn't accepted through Telegram.",
        "doesn't renew by itself",
        "the full months you haven't used are returned",
        "Give that number to the operator directly, not through Yosan.",
        "**Your Yosan username**",
        "not the whole question, until you delete your account",
        "If at least three people give a word the same meaning",
        "without names, amounts, dates or anything else in them",
        "If at least three people use the same pattern",
        "deleted one year after the payment is decided",
        "**Your contact number, if you sign up for a paid plan.**",
        "unless you give it as your contact number for a paid plan",
        "news about your payment, and reminders before and when your time ends",
        "The only exception is the proof of transfer",
        "your username and name, the date, the amount, the plan's length, the code",
        "deleted after 10 years",
    ),
    "ja": (
        "Yosan は有料のサービスです。最初の1か月は無料で",
        "支払わずに Yosan を使い続けられます",
        "お支払いが承認されると、アカウントはすぐに再開します。",
        "最後のお知らせは削除の7日前に1回送ります。",
        "無料の1か月を一度しか使えないようにするため",
        "### 有料プラン",
        "Telegram ではお支払いを受け付けません。",
        "自動では更新されません",
        "まだ使っていない丸1か月単位の分を返金します",
        "口座番号は Yosan に入力せず、運営者に直接伝えてください。",
        "**Yosan のユーザー名**",
        "質問の全文ではありません。アカウントを削除するまで保管します",
        "3人以上が同じ言葉に同じ意味を付けた場合",
        "お支払いの可否が決まってから1年後に削除されます",
        "**連絡先の電話番号（有料プランに申し込む場合）**",
        "有料プランの連絡先としてあなたが知らせた場合を除き",
        "お支払いについてのお知らせ、利用期間が終わる前と終わるとき",
        "唯一の例外は、プランの支払いのために送った振込の控えです",
        "あなたのユーザー名と名前、日付、金額、プランの期間、コード",
        "10年後に削除されます",
    ),
}
# v11's effective date in each language's version line; provisional until the release day is
# fixed (D139), and then it changes in all three and in What's new together.
EFFECTIVE_DATE: dict[Language, re.Pattern[str]] = {
    "id": re.compile(r"berlaku sejak (\d+) (\w+) (\d{4})\."),
    "en": re.compile(r"in effect from (\d+) (\w+) (\d{4})\."),
    "ja": re.compile(r"(\d{4})年(\d+)月(\d+)日から有効"),
}
MONTHS: dict[Language, tuple[str, ...]] = {
    "id": (
        "Januari",
        "Februari",
        "Maret",
        "April",
        "Mei",
        "Juni",
        "Juli",
        "Agustus",
        "September",
        "Oktober",
        "November",
        "Desember",
    ),
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
}
# How soon money is returned (D146): v11's sentence in each language, and Ava's one number,
# which the Paket page and the chats read from Ava.
RETURN_TIME: dict[Language, re.Pattern[str]] = {
    "id": re.compile(r"Uang dikembalikan paling lambat (\d+) hari kerja setelah pengelola"),
    "en": re.compile(r"The money is returned within (\d+) working days of the operator"),
    "ja": re.compile(r"口座番号を受け取ってから(\d+)営業日以内に行います"),
}
# How long a proof's check usually takes: v11's words, and the catalog's range the Paket page
# and the chats read.
CHECK_TIME: dict[Language, re.Pattern[str]] = {
    "id": re.compile(r"biasanya dalam (\d+)-(\d+) hari kerja"),
    "en": re.compile(r"usually within (\d+)-(\d+) working days"),
    "ja": re.compile(r"通常(\d+)〜(\d+)営業日"),
}
# D160's days: the extra days, the frozen days before the deletion, and the first reminder.
UNPAID_DAYS: dict[Language, tuple[re.Pattern[str], re.Pattern[str], re.Pattern[str]]] = {
    "id": (
        re.compile(r"Anda punya (\d+) hari tambahan"),
        re.compile(r"sudah dibekukan selama (\d+) hari"),
        re.compile(r"setiap hari sejak (\d+) hari sebelum masa pakai berakhir"),
    ),
    "en": (
        re.compile(r"you have (\d+) extra days"),
        re.compile(r"has been frozen for (\d+) days"),
        re.compile(r"every day from (\d+) days before your time ends"),
    ),
    "ja": (
        re.compile(r"さらに(\d+)日間使えます"),
        re.compile(r"凍結されたまま(\d+)日間"),
        re.compile(r"利用期間が終わる(\d+)日前から"),
    ),
}
WEB_LIB = Path(__file__).parents[3] / "web" / "src" / "lib"
WHATS_NEW = WEB_LIB / "whatsNew.ts"
FIRST_RELEASE_ID = re.compile(r"RELEASES: Release\[\] = \[\s*\{\s*id: '(\d{4}-\d{2}-\d{2})")


def _text(version: int, language: Language) -> str:
    return (TEXTS_DIR / f"v{version}.{language}.md").read_text()


def _flat(text: str) -> str:
    return " ".join(text.split())  # a phrase may wrap across lines


def _effective_date(language: Language) -> date:
    found = EFFECTIVE_DATE[language].search(_text(PUBLISHED, language))
    assert found is not None, f"v11.{language}.md has no effective date in its version line"
    if language == "ja":
        year, month, day = (int(part) for part in found.groups())
        return date(year, month, day)
    day, month_name, year = found.groups()
    return date(int(year), MONTHS[language].index(month_name) + 1, int(day))


def test_v11s_date_is_the_same_in_every_language_and_in_whats_new() -> None:
    """The date is provisional (D139): changing it in one place only would show a reader one
    day in the terms and another in What's new."""
    release = FIRST_RELEASE_ID.search(WHATS_NEW.read_text())
    assert release is not None, "web/src/lib/whatsNew.ts: no newest release id found"
    dates = {language: _effective_date(language) for language in LANGUAGES}
    assert dates == dict.fromkeys(LANGUAGES, date.fromisoformat(release.group(1)))


def test_the_return_time_is_the_same_in_every_language_and_in_avas_catalog() -> None:
    promised: list[int] = []
    for language in LANGUAGES:
        found = RETURN_TIME[language].search(_flat(_text(PUBLISHED, language)))
        assert found is not None, f"v11.{language}.md: the return time not found"
        promised.append(int(found.group(1)))
    assert promised == [MONEY_BACK_WORKING_DAYS] * len(LANGUAGES)


def test_the_check_time_is_the_same_in_every_language_and_in_avas_catalog() -> None:
    promised: list[tuple[int, int]] = []
    for language in LANGUAGES:
        found = CHECK_TIME[language].search(_flat(_text(PUBLISHED, language)))
        assert found is not None, f"v11.{language}.md: the check time not found"
        promised.append((int(found.group(1)), int(found.group(2))))
    assert promised == [PAYMENT_CHECK_WORKING_DAYS] * len(LANGUAGES)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_unpaid_days_are_the_ones_the_code_counts(language: Language) -> None:
    text = _flat(_text(PUBLISHED, language))
    found = [pattern.search(text) for pattern in UNPAID_DAYS[language]]
    days = [int(match.group(1)) for match in found if match is not None]
    assert days == [GRACE_DAYS, FROZEN_FOR.days, ENDS_SOON_DAYS]


@pytest.mark.parametrize("language", LANGUAGES)
def test_v11_names_no_free_plan(language: Language) -> None:
    text = _text(PUBLISHED, language)
    names = ("paket Gratis", "Gratis)", "free plan", "無料プラン")
    assert [name for name in names if name in text] == []


def test_the_published_version_is_11_and_asks_everyone_again() -> None:
    assert (CURRENT_VERSION, REQUIRED_VERSION) == (PUBLISHED, PUBLISHED)


@pytest.mark.parametrize("language", LANGUAGES)
def test_v11_drops_what_paid_plans_make_untrue(language: Language) -> None:
    before, now = _flat(_text(10, language)), _flat(_text(PUBLISHED, language))
    assert [phrase for phrase in NO_LONGER_TRUE[language] if phrase not in before] == []
    assert [phrase for phrase in NO_LONGER_TRUE[language] if phrase in now] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v11_says_how_plans_are_paid_and_what_is_kept(language: Language) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [passage for passage in NEW_PASSAGES[language] if passage not in text] == []


def test_the_number_of_people_v11_names_is_the_one_the_code_asks_for() -> None:
    """The texts spell the number out; a changed MIN_PEOPLE must change them too."""
    assert MIN_PEOPLE == PEOPLE_NAMED_IN_V11


def test_adding_an_email_asks_for_v11s_email_clause() -> None:
    assert NOTICE_VERSION == EMAIL_CLAUSE_VERSION


@pytest.mark.parametrize("version", range(5, PUBLISHED))
async def test_someone_on_v5_to_v10_is_asked_again(databases: Databases, version: int) -> None:
    """Telegram and the web both ask this route whether the agreement is owed."""
    user_id = await ready_person(databases.app, has_accepted=False)
    async with databases.app.begin() as connection:
        before = datetime.now(UTC) - timedelta(days=1)
        await record_acceptance(connection, user_id, version, AgreementChannel.BOT, before)
    async with ava_client(databases.app) as client:
        found = await client.get(f"/v1/people/telegram/{TELEGRAM_ID}", headers=headers())
    assert found.json()["needs_agreement"] is True


async def test_a_newcomer_on_telegram_or_the_web_is_shown_v11_and_must_accept_it(
    databases: Databases,
) -> None:
    """The bot and the web both show /v1/agreement's version and send it back on Accept."""
    person = {"telegram_user_id": 616161, "display_name": "New Person", "username": "new_person"}
    async with ava_client(databases.app) as client:
        shown = (await client.get("/v1/agreement", headers=headers())).json()
        on_v10 = await client.post(
            "/v1/people/telegram", json={**person, "accepted_version": 10}, headers=headers()
        )
        on_v11 = await client.post(
            "/v1/people/telegram",
            json={**person, "accepted_version": PUBLISHED, "channel": "web"},
            headers=headers(),
        )
    assert (shown["version"], shown["text"].count("Versi 11,")) == (PUBLISHED, 1)
    assert (on_v10.status_code, on_v11.json()["needs_agreement"]) == (409, False)


async def test_a_whatsapp_starter_is_shown_v11_and_accepts_it(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        [summary] = await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
    async with databases.owner.connect() as connection:
        accepted = await connection.scalar(select(agreement_acceptances.c.version))
    assert f"versi {PUBLISHED}" in summary and ID.whatsapp_terms in summary
    assert UNPAID_POINT["id"] in summary and FINGERPRINT_POINT["id"] in summary
    assert accepted == PUBLISHED


async def test_tell_terms_finds_nobody_since_v11_is_asked_not_told(databases: Databases) -> None:
    """Someone on v9 was owed v10's notice; now they read v11 itself when asked to accept it."""
    user_id = await ready_person(databases.app, has_accepted=False)
    async with databases.app.begin() as connection:
        await record_acceptance(connection, user_id, 9, AgreementChannel.BOT, datetime.now(UTC))
    async with ava_client(databases.app) as client:
        counts = (await client.get("/v1/terms-notice/counts", headers=headers())).json()
    assert counts_lines(counts) == [
        "agreement v10, owed the notice:",
        "telegram: id 0, en 0, ja 0",
        "whatsapp (with their next reply): id 0, en 0, ja 0",
    ]
