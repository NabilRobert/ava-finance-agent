"""Agreement v9 (D121, bug 137): v8 corrected. v1 to v8 said a deletion makes the copies in
backups unreadable; a backup keeps them, key included, until it expires. v9 also says how long
drafts are kept, that the deleted account's random id stays, and what assets store. Only new
people accepted v9; nobody already in was asked again. Who is shown or told the newest version
is tested with it (test_agreement_v10.py)."""

import difflib
from typing import Literal

import pytest

from ava.agreement import TEXTS_DIR, VERSIONS, AgreementVersion, Language

PUBLISHED = 9
LANGUAGES: list[Language] = ["id", "en", "ja"]
# v8's false claim, in each language: the destroyed key makes the backups' copies unreadable.
FALSE_CLAIM: dict[Language, tuple[str, ...]] = {
    "id": ("kunci enkripsi Anda dimusnahkan", "salinan di cadangan tidak bisa dibaca"),
    "en": ("encryption key is destroyed", "copies in backups can't be read"),
    "ja": ("暗号化の鍵も破棄", "バックアップに残った写しは読めなくなります"),
}
# What v9 says instead: only the operator can open a backup, and a restore deletes again.
CORRECTION: dict[Language, tuple[str, ...]] = {
    "id": ("hanya pengelola yang bisa membukanya", "data Anda dihapus lagi"),
    "en": ("only the operator can open them", "your data is deleted again"),
    "ja": ("開けるのは運営者だけ", "あなたのデータはもう一度削除されます"),
}
# What else v9 says (D121): entry drafts go after 7 days and asset drafts stay; the assets
# item, own kinds included; and the deleted account's random id and time, kept on purpose.
NEW_PASSAGES: dict[Language, tuple[str, ...]] = {
    "id": (
        "Draf transaksi yang tidak Anda simpan atau batalkan dihapus otomatis setelah 7 hari.",
        "Draf aset disimpan sampai Anda menyimpan atau membatalkannya.",
        "**Aset, jika Anda menyalakannya:**",
        "termasuk jenis yang Anda buat sendiri",
        "Yosan tetap menyimpan ID acak akun Anda dan waktu penghapusannya",
    ),
    "en": (
        "Entry drafts you don't save or drop are deleted automatically after 7 days.",
        "Asset drafts are kept until you save or drop them.",
        "**Assets, if you switch them on:**",
        "including kinds you create yourself",
        "Yosan still keeps your account's random ID and when it was deleted",
    ),
    "ja": (
        "保存も取り消しもしなかった記録の下書きは、7日後に自動で削除されます。",
        "資産の下書きは、保存するか取り消すまで保管されます。",
        "**資産（オンにした場合）**",
        "自分で作った種類を含む",
        "アカウントのランダムな ID と削除した日時",
    ),
}
# The assets notice's claim that the operator never sees them, which bug 142 found untrue:
# an Ask exchange about assets shows on the admin page. v9 mustn't repeat it.
OPERATOR_NEVER_SEES: dict[Language, str] = {
    "id": "tidak pernah nama, nilai atau jumlah asetmu",
    "en": "never the names, values",
    "ja": "名前、金額、件数は見えません",
}
EditKind = Literal["replace", "insert after"]
# The only edits v9 makes to v8: what, from and to which of v8's 1-based lines, and how many
# lines v9 has there. The version line, the drafts sentence, the assets item after "Your
# businesses", and the deletion item's sentences.
V8_EDITS: dict[Language, list[tuple[EditKind, int, int, int]]] = {
    "id": [
        ("replace", 3, 3, 1),
        ("replace", 94, 95, 3),
        ("insert after", 107, 107, 3),
        ("replace", 209, 211, 6),
    ],
    "en": [
        ("replace", 3, 3, 1),
        ("replace", 91, 93, 4),
        ("insert after", 103, 103, 3),
        ("replace", 197, 199, 6),
    ],
    "ja": [
        ("replace", 3, 3, 1),
        ("replace", 51, 51, 1),
        ("insert after", 54, 54, 1),
        ("replace", 90, 90, 1),
    ],
}


def _text(version: int, language: Language) -> str:
    return (TEXTS_DIR / f"v{version}.{language}.md").read_text()


def _flat(text: str) -> str:
    return " ".join(text.split())  # a phrase may wrap across lines


def test_v9_asked_nobody_again() -> None:
    assert AgreementVersion(PUBLISHED, needs_acceptance=False) in VERSIONS


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_drops_the_claim_that_backups_cannot_be_read(language: Language) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [phrase for phrase in FALSE_CLAIM[language] if phrase in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_says_who_can_open_a_backup_and_that_a_restore_deletes_again(
    language: Language,
) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [phrase for phrase in CORRECTION[language] if phrase not in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_says_how_long_drafts_stay_what_assets_store_and_which_id_is_kept(
    language: Language,
) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [phrase for phrase in NEW_PASSAGES[language] if phrase not in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_never_says_the_operator_cannot_see_assets(language: Language) -> None:
    assert OPERATOR_NEVER_SEES[language] not in _flat(_text(PUBLISHED, language))


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_makes_only_the_intended_edits_to_v8(language: Language) -> None:
    v8_lines = _text(8, language).splitlines()
    v9_lines = _text(PUBLISHED, language).splitlines()
    matcher = difflib.SequenceMatcher(a=v8_lines, b=v9_lines, autojunk=False)
    edits: list[tuple[EditKind, int, int, int]] = []
    for tag, v8_start, v8_end, v9_start, v9_end in matcher.get_opcodes():
        v9_count = v9_end - v9_start
        if tag == "insert":
            edits.append(("insert after", v8_start, v8_start, v9_count))
        elif tag != "equal":  # a deleted line is a "replace" with no v9 lines here
            edits.append(("replace", v8_start + 1, v8_end, v9_count))
    assert edits == V8_EDITS[language]
