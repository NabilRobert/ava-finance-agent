"""Agreement v10 (D126): two sentences of v9 change. Asset drafts nobody saves or drops now go
after 7 days, like entry drafts (D127), and what Yosan learns from a name saved with the
model's category is kept, like the words a person teaches (D123). Only new people accepted
v10; nobody already in was asked again. Who is shown the newest version is tested with it
(test_agreement_v11.py)."""

import difflib
from typing import Literal

import pytest

from ava.agreement import TEXTS_DIR, VERSIONS, AgreementVersion, Language

PUBLISHED = 10
LANGUAGES: list[Language] = ["id", "en", "ja"]
# v9's promise that asset drafts stay, untrue once the daily purge deletes them (D127).
ASSET_DRAFTS_STAY: dict[Language, str] = {
    "id": "Draf aset disimpan sampai Anda menyimpan atau membatalkannya.",
    "en": "Asset drafts are kept until you save or drop them.",
    "ja": "資産の下書きは、保存するか取り消すまで保管されます。",
}
# What v10 says instead, and what it adds about a kept guess.
NEW_SENTENCES: dict[Language, tuple[str, ...]] = {
    "id": (
        "Draf transaksi dan draf aset yang tidak Anda simpan atau batalkan dihapus otomatis"
        " setelah 7 hari.",
        "begitu pula apa yang dipelajari Yosan dari nama transaksi saat Anda menyimpannya"
        " dengan kategori tebakan Yosan.",
    ),
    "en": (
        "Entry and asset drafts you don't save or drop are deleted automatically after 7 days.",
        "and so is what Yosan learns from an entry's name when you save it with the category"
        " Yosan guessed.",
    ),
    "ja": (
        "保存も取り消しもしなかった記録と資産の下書きは、7日後に自動で削除されます。",
        "Yosan が推測したカテゴリーのまま記録を保存したときに、記録の名前から Yosan"
        " が学んだことも保管されます。",
    ),
}
EditKind = Literal["replace", "insert after"]
# The only edits v10 makes to v9: the version line and the entries item's sentences.
V9_EDITS: dict[Language, list[tuple[EditKind, int, int, int]]] = {
    "id": [("replace", 3, 3, 1), ("replace", 94, 96, 4)],
    "en": [("replace", 3, 3, 1), ("replace", 91, 94, 4)],
    "ja": [("replace", 3, 3, 1), ("replace", 51, 51, 1)],
}


def _text(version: int, language: Language) -> str:
    return (TEXTS_DIR / f"v{version}.{language}.md").read_text()


def _flat(text: str) -> str:
    return " ".join(text.split())  # a phrase may wrap across lines


def test_v10_asked_nobody_again() -> None:
    assert AgreementVersion(PUBLISHED, needs_acceptance=False) in VERSIONS


@pytest.mark.parametrize("language", LANGUAGES)
def test_v10_no_longer_says_asset_drafts_stay(language: Language) -> None:
    assert ASSET_DRAFTS_STAY[language] not in _flat(_text(PUBLISHED, language))


@pytest.mark.parametrize("language", LANGUAGES)
def test_v10_says_drafts_go_after_7_days_and_kept_guesses_are_learned(language: Language) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [sentence for sentence in NEW_SENTENCES[language] if sentence not in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v10_makes_only_the_intended_edits_to_v9(language: Language) -> None:
    v9_lines = _text(9, language).splitlines()
    v10_lines = _text(PUBLISHED, language).splitlines()
    matcher = difflib.SequenceMatcher(a=v9_lines, b=v10_lines, autojunk=False)
    edits: list[tuple[EditKind, int, int, int]] = []
    for tag, v9_start, v9_end, v10_start, v10_end in matcher.get_opcodes():
        v10_count = v10_end - v10_start
        if tag == "insert":
            edits.append(("insert after", v9_start, v9_start, v10_count))
        elif tag != "equal":  # a deleted line is a "replace" with no v10 lines here
            edits.append(("replace", v9_start + 1, v9_end, v10_count))
    assert edits == V9_EDITS[language]
