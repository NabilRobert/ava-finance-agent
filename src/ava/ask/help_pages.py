"""Yosan's help pages, read whole (D124): one page a context, in src/ava/ask/help/.

The help tool hands the model the asker's context's whole page. The pages are short, so
this costs a few hundred tokens and no embedding call, and the model reads the section
that fits the question itself. A test keeps each page small enough to stay that cheap.
The common how-to questions don't reach the model at all: help_answers.py answers them.
"""

from functools import cache
from pathlib import Path

from ava.ask.help_answers import AskContext

HELP_DIR = Path(__file__).parent / "help"


@cache
def help_page(context: AskContext) -> str:
    """The context's whole help page, as written."""
    return (HELP_DIR / f"{context}.md").read_text(encoding="utf-8")
