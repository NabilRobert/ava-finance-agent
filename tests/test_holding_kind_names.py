"""The bot and the web name the fixed holding kinds with the same words in each language
(src/ava/holdings/kind_names.py: FIXED_KIND_NAMES, web/src/i18n/*/assets.ts: assets.kinds),
so a custom kind refused for one is refused for the other."""

import re
from pathlib import Path

import pytest

from ava.holdings.kind_names import FIXED_KIND_NAMES

WEB_MESSAGES = Path(__file__).parents[1] / "web" / "src" / "i18n"
KINDS_BLOCK = re.compile(r"^    kinds: \{\n(?P<lines>.*?)^    \},", re.MULTILINE | re.DOTALL)
KIND_LINE = re.compile(r"^\s+(?P<kind>\w+): '(?P<name>[^']+)',$", re.MULTILINE)


def web_kind_names(language: str) -> dict[str, str]:
    """`assets.kinds` from the web's messages, read as text: one `kind: 'Name',` a line."""
    messages = (WEB_MESSAGES / language / "assets.ts").read_text()
    block = KINDS_BLOCK.search(messages)
    assert block is not None, f"no assets.kinds block in web/src/i18n/{language}/assets.ts"
    return {line["kind"]: line["name"] for line in KIND_LINE.finditer(block["lines"])}


@pytest.mark.parametrize("language", sorted(FIXED_KIND_NAMES))
def test_the_bot_names_the_fixed_kinds_as_the_web_does(language: str) -> None:
    bot_names = {str(kind): name for kind, name in FIXED_KIND_NAMES[language].items()}
    assert bot_names == web_kind_names(language)
