"""Agreement v8 (D100): email on the web, Cloudflare Turnstile, code reports, the protections,
more rights and disputes in Jakarta. Nobody already in was asked to accept it again."""

import pytest

from ava.agreement import TEXTS_DIR, VERSIONS, AgreementVersion, Language

PUBLISHED = 8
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


def test_v8_asked_nobody_again() -> None:
    assert AgreementVersion(PUBLISHED, needs_acceptance=False) in VERSIONS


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
