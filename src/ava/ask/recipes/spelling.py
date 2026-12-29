"""One slip of the keyboard (D155's second look): "kpoi" for "kopi", "belnja" for "belanja".

A slip is one letter wrong, one missing, one extra, or two neighbours swapped. Plain code:
the standard library has no edit distance (difflib scores likeness, not slips), and a
library for one comparison would be heavier than the problem.
"""

from collections.abc import Iterable


def _is_swap_or_one_wrong(written: str, known: str) -> bool:
    """Same length: one letter differs, or two neighbours are swapped."""
    differs = [
        at for at, (one, other) in enumerate(zip(written, known, strict=True)) if one != other
    ]
    if len(differs) == 1:
        return True
    if len(differs) != 2 or differs[1] != differs[0] + 1:
        return False
    first, second = differs
    return written[first] == known[second] and written[second] == known[first]


def _is_one_letter_more(longer: str, shorter: str) -> bool:
    return any(longer[:at] + longer[at + 1 :] == shorter for at in range(len(longer)))


def is_one_slip(written: str, known: str) -> bool:
    """Whether `written` is `known` with exactly one slip (the same word is no slip)."""
    if written == known:
        return False
    if len(written) == len(known):
        return _is_swap_or_one_wrong(written, known)
    shorter, longer = sorted((written, known), key=len)
    return len(longer) - len(shorter) == 1 and _is_one_letter_more(longer, shorter)


def words_one_slip_from(written: str, known_words: Iterable[str]) -> frozenset[str]:
    """Every known word one slip from `written`."""
    near = (word for word in known_words if abs(len(word) - len(written)) <= 1)
    return frozenset(word for word in near if is_one_slip(written, word))
