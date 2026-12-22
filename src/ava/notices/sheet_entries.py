"""The Catatan tabs' notice (sheet 2.1, D49): what switching the sheet's Catatan and Per
bulan tabs on means, shown before their switch.

Like the sheet's own notice (sheet.py), it is versioned text, one Markdown file per version
and language (`texts/sheet_entries/v1.id.md`), Indonesian binding. A person's choice records
the version they saw, in `feature_choices` under `google_sheet_entries`.
"""

from ava.agreement import Language
from ava.notices import read_notice

NOTICE_VERSION = 1  # a new version is a new set of text files and this number


def notice_text(language: Language) -> str:
    return read_notice("sheet_entries", NOTICE_VERSION, language)
