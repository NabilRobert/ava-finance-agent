"""The WhatsApp Business profile's command list (docs/deploy.md, "Profile text") stays in
step with the words Yosan understands, and fits WhatsApp's limits.

The text is set by hand on the phone, so the doc is its one copy; this reads it from there.
"""

import re
from pathlib import Path
from typing import Final

from whatsapp.words import WORDS

DEPLOY_DOC: Final = Path(__file__).parents[2] / "docs" / "deploy.md"
ABOUT_LIMIT: Final = 139  # WhatsApp Business's About field
DESCRIPTION_LIMIT: Final = 512  # WhatsApp Business's Description field
FENCED_TEXT: Final = re.compile(r"```text\n(.*?)\n```", re.S)
NAMED_WORDS: Final = re.compile(r"Words it names: (.*?)\.\n", re.S)


def _profile_section() -> str:
    doc = DEPLOY_DOC.read_text()
    start = doc.index("### Profile text")
    return doc[start : doc.index("\n## ", start)]


def _about_and_description() -> tuple[str, str]:
    about, description = FENCED_TEXT.findall(_profile_section())
    return about, description


def _named_words() -> list[str]:
    match = NAMED_WORDS.search(_profile_section())
    assert match is not None, "the profile section must list the words it names"
    return re.findall(r"`([^`]+)`", match.group(1))


def _indonesian_words() -> set[str]:
    return {spelling for spellings in WORDS.values() for spelling in spellings["id"]}


def test_both_profile_texts_fit_whatsapps_limits() -> None:
    about, description = _about_and_description()
    assert len(about) <= ABOUT_LIMIT
    assert len(description) <= DESCRIPTION_LIMIT


def test_every_word_the_profile_names_is_a_word_yosan_understands() -> None:
    unknown = set(_named_words()) - _indonesian_words()
    assert not unknown, f"update the profile text in docs/deploy.md: {sorted(unknown)}"


def test_every_word_listed_is_in_the_profile_text_itself() -> None:
    about, description = _about_and_description()
    text = f"{about}\n{description}".lower()
    missing = [word for word in _named_words() if word not in text]
    assert not missing, f"listed but not in the profile text: {missing}"
