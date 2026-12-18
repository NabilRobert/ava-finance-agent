"""The Catatan tabs' notice (sheet 2.1, D49): what switching the sheet's Catatan and Per
bulan tabs on means, shown before their switch.

Like the sheet's own notice (src/ava/sheet_notice/), it is versioned text, one Markdown file
per version and language (`texts/v1.id.md`), Indonesian binding. A person's choice records
the version they saw, in `feature_choices` under `google_sheet_entries`.
"""

from pathlib import Path

from ava.agreement import Language

TEXTS_DIR = Path(__file__).parent / "texts"
NOTICE_VERSION = 1  # a new version is a new set of text files and this number


def notice_text(language: Language) -> str:
    return (TEXTS_DIR / f"v{NOTICE_VERSION}.{language}.md").read_text(encoding="utf-8")
