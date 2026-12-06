"""Bold and italics that work in Japanese, where words have no spaces between them.

Markdown only lets `**` open bold where a space or punctuation sits on its outside, so
"食費は**¥3,050**です" stays as written. The web uses markdown-it-cjk-friendly for this
(web/src/lib/answer.ts); its Python port needs markdown-it-py below 4 and has had no
release since its first week, so the bot carries the same rule here instead: a wide
(Chinese, Japanese, Korean) character beside the marks counts like punctuation.

markdown-it-py has no hook for this check, so `use_cjk_friendly_emphasis` swaps in this
version of `StateInline.scanDelims`. It changes nothing unless a wide character is next
to the marks.
"""

import unicodedata

from markdown_it.common.utils import isMdAsciiPunct, isPunctChar, isWhiteSpace
from markdown_it.rules_inline.state_inline import Scanned, StateInline

_markdown_scan = StateInline.scanDelims


def _is_wide(char: str) -> bool:
    return unicodedata.east_asian_width(char) in "WF"


def _is_punctuation(char: str) -> bool:
    return isMdAsciiPunct(ord(char)) or isPunctChar(char) or _is_wide(char)


def _scan_delims(state: StateInline, start: int, canSplitWord: bool) -> Scanned:
    scanned = _markdown_scan(state, start, canSplitWord)
    before = state.src[start - 1] if start > 0 else " "
    after_index = start + scanned.length
    after = state.src[after_index] if after_index < state.posMax else " "
    if not (_is_wide(before) or _is_wide(after)):
        return scanned
    is_before_space, is_after_space = isWhiteSpace(ord(before)), isWhiteSpace(ord(after))
    is_before_mark, is_after_mark = _is_punctuation(before), _is_punctuation(after)
    left = not (is_after_space or (is_after_mark and not (is_before_space or is_before_mark)))
    right = not (is_before_space or (is_before_mark and not (is_after_space or is_after_mark)))
    can_open = left and (canSplitWord or not right or is_before_mark)
    can_close = right and (canSplitWord or not left or is_after_mark)
    return Scanned(can_open, can_close, scanned.length)


def use_cjk_friendly_emphasis() -> None:
    StateInline.scanDelims = _scan_delims  # pyright: ignore[reportAttributeAccessIssue]
