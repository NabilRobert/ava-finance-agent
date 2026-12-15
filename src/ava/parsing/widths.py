"""Letters typed in another width, read as they look, for the holding reader.

A person's own kind is saved read as it looks (category_names.py: tidy_name, NFKC), so
half-width katakana are kept full-width and full-width Latin letters plain. A message is
not normalised that way (clean_text keeps "25\u00b2" from becoming 252), so the reader folds
only the width forms: half-width katakana, full-width Latin and Arabic presentation forms.
Full-width digits stay as typed, so they are still refused as digits outside 0 to 9
(amount.py: has_foreign_digits).
"""

import re
import unicodedata
from typing import Final

# Halfwidth and Fullwidth Forms less the full-width digits (U+FF10-U+FF19), and the two
# blocks of Arabic Presentation Forms.
_WIDTH_FORMS: Final = re.compile("[\\uff01-\\uff0f\\uff1a-\\uffef\\ufb50-\\ufdff\\ufe70-\\ufefe]+")


def _as_it_looks(run: re.Match[str]) -> str:
    # A whole run at once: a half-width kana and its voicing mark make one letter.
    return unicodedata.normalize("NFKC", run.group()).lower()


def fold_widths(cleaned: str) -> str:
    """Half-width katakana made full-width, full-width Latin made plain; digits kept."""
    return _WIDTH_FORMS.sub(_as_it_looks, cleaned)
