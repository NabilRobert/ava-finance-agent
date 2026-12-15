"""The Google Sheet's notice (D49, D62): what connecting a sheet means, shown before its switch.

Like the assets notice (src/ava/assets_notice/), it is versioned text, one Markdown file per
version and language (`texts/v1.id.md`), Indonesian binding. A person's sheet choice records
the version they saw, in `feature_choices` under `google_sheet`.
"""

from pathlib import Path

from ava.agreement import Language

TEXTS_DIR = Path(__file__).parent / "texts"
NOTICE_VERSION = 1  # a new version is a new set of text files and this number


def notice_text(language: Language) -> str:
    return (TEXTS_DIR / f"v{NOTICE_VERSION}.{language}.md").read_text(encoding="utf-8")
