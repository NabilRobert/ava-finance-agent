"""Agreement v8 (D100): email on the web, Cloudflare Turnstile, code reports, the protections,
more rights and disputes in Jakarta. Only new people accept it; nobody already in is asked
again, and adding an email asks for the email clause's new version."""

from datetime import UTC, datetime, timedelta

import pytest

from ava.agreement import CURRENT_VERSION, REQUIRED_VERSION, TEXTS_DIR, Language
from ava.agreement.acceptance import record_acceptance
from ava.metadata.vocabulary import AgreementChannel
from ava.signin.email_terms import NOTICE_VERSION

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.whatsapp_people import TELEGRAM_ID, ready_person

PUBLISHED = 8
REQUIRED_SINCE_V5 = 5  # v6, v7 and v8 each asked nobody already in to accept again
EMAIL_CLAUSE_VERSION = 2  # v8's email clause: the welcome email and Cloudflare Turnstile
# Words each language's v8 must carry: its date, the welcome email and the 7-day clean-up,
# Cloudflare, the code report's link, SumoPod's company, the consumer law, where the data
# is stored, the court, the run records (what Yosan did with each message), and that anyone
# can sign up but use is limited (bug 104), the chat kept for 90 days (D37), and what a
# paused person can still do, and that what you enter and upload is your responsibility.
V8_WORDS: dict[Language, tuple[str, ...]] = {
    "id": (
        "24 Desember 2026",
        "email sambutan",
        "dalam 7 hari",
        "**Cloudflare Turnstile**",
        'tautan "Laporkan"',
        "PT Koding Kreasi Indonesia",
        "UU Nomor 8 Tahun 1999",
        "disimpan di Indonesia",
        "Pengadilan Negeri di Jakarta",
        "apa yang dilakukan Yosan dengan setiap pesan",
        "Siapa pun bisa mendaftar, tetapi pemakaiannya dibatasi",
        "**Obrolan Anda dengan Yosan:**",
        "disimpan selama 90 hari",
        "Anda tetap bisa masuk untuk membaca, memperbaiki, mengunduh, atau menghapus data Anda",
        "Anda bertanggung jawab atas apa yang Anda catat dan berkas yang Anda unggah",
    ),
    "en": (
        "24 December 2026",
        "welcome email",
        "within 7 days",
        "**Cloudflare Turnstile**",
        'the "Report it" link',
        "PT Koding Kreasi Indonesia",
        "Law 8 of 1999",
        "stored in Indonesia",
        "Jakarta",
        "A record of what Yosan did with each message",
        "Anyone can sign up, but use is limited",
        "**Your chat with Yosan:**",
        "kept for 90 days",
        "You can still sign in to read, correct, download or delete your data",
        "You're responsible for what you enter and the files you upload",
    ),
    "ja": (
        "2026年12月24日",
        "歓迎メール",
        "7日以内",
        "**Cloudflare Turnstile**",
        "「報告する」リンク",
        "PT Koding Kreasi Indonesia",
        "1999年法律第8号",
        "インドネシアに保管",
        "ジャカルタの地方裁判所",
        "メッセージごとに Yosan が何をしたかの処理記録",
        "誰でも登録できますが、利用には制限があります",
        "**Yosan とのチャット**",
        "90日間保管します",
        "それでもサインインして、データを読む、訂正する、ダウンロードする、削除することはでき",
        "入力した内容とアップロードしたファイルについては",
    ),
}
# v7's lines that stopped being true: an email only from the account page, the sign-in link
# from /web as the only thing to keep to yourself, and the operator approving each person
# and their wait for it, and an invitation to join (D78 lets everyone in; only a business and
# its members wait).
V7_ONLY: dict[Language, tuple[str, ...]] = {
    "id": (
        "hanya jika Anda menambahkannya di halaman akun",
        "tautan masuk dari /web",
        "menyetujui setiap orang",
        "menunggu persetujuan",
        "khusus undangan",
    ),
    "en": (
        "only if you add one on your account page",
        "sign-in link from /web",
        "approves each person",
        "wait for approval",
        "open by invitation",
    ),
    "ja": (
        "アカウントページで追加したときだけ",
        "/web で受け取るサインインリンク",
        "利用者・事業・メンバーを一人ずつ承認",
        "承認待ち",
        "招待制",
    ),
}
LANGUAGES: list[Language] = ["id", "en", "ja"]


def _text(language: Language) -> str:
    return (TEXTS_DIR / f"v{PUBLISHED}.{language}.md").read_text()


def test_the_published_version_is_8_and_asks_nobody_again() -> None:
    assert (CURRENT_VERSION, REQUIRED_VERSION) == (PUBLISHED, REQUIRED_SINCE_V5)


def test_adding_an_email_asks_for_v8s_email_clause() -> None:
    assert NOTICE_VERSION == EMAIL_CLAUSE_VERSION


@pytest.mark.parametrize("language", LANGUAGES)
def test_v8_says_what_it_adds(language: Language) -> None:
    text = " ".join(_text(language).split())  # a phrase may wrap across lines
    missing = [word for word in V8_WORDS[language] if word not in text]
    assert missing == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v8_drops_v7s_lines_that_stopped_being_true(language: Language) -> None:
    text = " ".join(_text(language).split())  # a phrase may wrap across lines
    kept = [phrase for phrase in V7_ONLY[language] if phrase in text]
    assert kept == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v8_has_no_unfilled_blanks(language: Language) -> None:
    text = _text(language)
    assert [blank for blank in ("[date]", "[country]", "[city]") if blank in text] == []


async def test_someone_who_accepted_v7_is_not_asked_again(databases: Databases) -> None:
    """Telegram and the web both ask this route whether the agreement is owed."""
    user_id = await ready_person(databases.app, has_accepted=False)
    async with databases.app.begin() as connection:
        before = datetime.now(UTC) - timedelta(days=1)
        await record_acceptance(connection, user_id, PUBLISHED - 1, AgreementChannel.BOT, before)
    async with ava_client(databases.app) as client:
        found = await client.get(f"/v1/people/telegram/{TELEGRAM_ID}", headers=headers())
    assert found.json()["needs_agreement"] is False
