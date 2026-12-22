"""The notices shown before a person switches a feature on (D49), one module per notice.

A notice is versioned text, like the agreement (src/ava/agreement/): one Markdown file per
version and language (`texts/<notice>/v1.id.md`), Indonesian binding. Each module holds its
notice's current version; a person's choice records the version they saw.
"""

from pathlib import Path

from ava.agreement import Language

TEXTS_DIR = Path(__file__).parent / "texts"


def read_notice(notice: str, version: int, language: Language) -> str:
    """The text of one notice (its folder under `texts/`) at this version, in this language."""
    return (TEXTS_DIR / notice / f"v{version}.{language}.md").read_text(encoding="utf-8")
