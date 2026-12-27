"""The assets notice (D51, AS16): what switching assets on means, shown before the switch.

Like the agreement (src/ava/agreement/), it is versioned text, one Markdown file per
version and language (`texts/assets/v1.id.md`), Indonesian binding. A new version changes only
this notice, never the agreement, and a person's choice records the version they saw.
"""

from ava.agreement import Language
from ava.notices import read_notice

# A new version is a new set of text files and this number. People already on assets stay on:
# the switch reads the newest choice, not its version, and only switching on again needs the
# current one. v2 (D121, bug 142) says an Ask exchange about assets shows on the admin page,
# and names the note.
NOTICE_VERSION = 2


def notice_text(language: Language) -> str:
    return read_notice("assets", NOTICE_VERSION, language)
