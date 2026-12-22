"""The Google Sheet's notice (D49, D62): what connecting a sheet means, shown before its switch.

Like the assets notice (assets.py), it is versioned text, one Markdown file per
version and language (`texts/sheet/v1.id.md`), Indonesian binding. A person's sheet choice records
the version they saw, in `feature_choices` under `google_sheet`.
"""

from ava.agreement import Language
from ava.notices import read_notice

NOTICE_VERSION = 1  # a new version is a new set of text files and this number


def notice_text(language: Language) -> str:
    return read_notice("sheet", NOTICE_VERSION, language)
