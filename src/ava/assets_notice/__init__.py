"""The assets notice (D51, AS16): what switching assets on means, shown before the switch.

Like the agreement (src/ava/agreement/), it is versioned text, one Markdown file per
version and language (`texts/v1.id.md`), Indonesian binding. A new version changes only
this notice, never the agreement, and a person's choice records the version they saw.
"""

from pathlib import Path

from ava.agreement import Language

TEXTS_DIR = Path(__file__).parent / "texts"
NOTICE_VERSION = 1  # a new version is a new set of text files and this number


def notice_text(language: Language) -> str:
    return (TEXTS_DIR / f"v{NOTICE_VERSION}.{language}.md").read_text(encoding="utf-8")
