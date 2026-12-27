"""How the router's phrase tables are matched (ask/router_phrases.py, ask/help_phrases.py).

Latin fragments match as whole words, with an Indonesian -ku, -mu or -nya ending allowed;
Japanese fragments match anywhere, since Japanese has no spaces.
"""

import re

Phrases = tuple[str, ...]
PhraseTable = tuple[re.Pattern[str], ...]

LATIN = "0-9A-Za-zÀ-ɏ"
FIRST_JAPANESE_CODE_POINT = 0x3000  # CJK punctuation, kana and kanji all sit above it


def _is_japanese(fragment: str) -> bool:
    return any(ord(character) >= FIRST_JAPANESE_CODE_POINT for character in fragment)


def compile_phrase(fragment: str) -> re.Pattern[str]:
    if _is_japanese(fragment):
        return re.compile(fragment, re.IGNORECASE)
    # Latin letters only as the edge, so "私のSahamは" still holds the word "Saham".
    edge_before, edge_after = rf"(?<![{LATIN}'])", rf"(?![{LATIN}])"
    return re.compile(rf"{edge_before}(?:{fragment})(?:ku|mu|nya)?{edge_after}", re.IGNORECASE)


def phrase_table(fragments: Phrases) -> PhraseTable:
    return tuple(compile_phrase(fragment) for fragment in fragments)


def has_phrase(patterns: PhraseTable, text: str) -> bool:
    return any(pattern.search(text) for pattern in patterns)
