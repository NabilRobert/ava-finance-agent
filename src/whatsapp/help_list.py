"""WhatsApp's help: every typed word, grouped, each with what it does, in one message.

WhatsApp has no command menu, so "bantuan", "/help", "/start" and "?" answer with the whole
list (bug hunt 113). The words come from words.py's table, with their Telegram slash forms
beside them, and what they do from help_lines.py. HELP_GROUPS places every Word, and a test
fails if one is missing, so a new word shows up here once it is placed and described. Help
never reaches a model. Strangers get the newcomer guide instead (D70), before any word.
"""

from typing import Final

from whatsapp.context import Voice
from whatsapp.help_lines import HELP_LINES, HelpGroup, HelpLines
from whatsapp.words import WORDS, Word

HELP_GROUPS: Final[tuple[tuple[HelpGroup, tuple[Word, ...]], ...]] = (
    (HelpGroup.RECORD, ()),
    (HelpGroup.DRAFT, (Word.YES, Word.EDIT, Word.CANCEL)),
    (HelpGroup.ASK, (Word.THIS_MONTH, Word.LEFT, Word.BY_CATEGORY, Word.NEW_TOPIC)),
    (HelpGroup.WEB, (Word.WEB,)),
    (HelpGroup.SUMMARY, (Word.SUMMARY_OFF, Word.SUMMARY_ON)),
    (HelpGroup.SETTINGS, (Word.SETTINGS,)),
    (HelpGroup.REPORT, (Word.REPORT,)),
    (HelpGroup.DATA, (Word.DELETE, Word.UNDO)),
    (HelpGroup.CONNECT, (Word.CONNECT,)),
    (HelpGroup.ASKED, (Word.AGREE, Word.NOT_ME, Word.LATER, Word.SKIP)),
    (HelpGroup.MORE, (Word.HELP, Word.NOT_ON_WHATSAPP)),
)
SLASH: Final = "/"


def help_text(voice: Voice, is_reports_on: bool) -> str:
    """The whole list in the person's language; the report group only while reports are on,
    as "lapor" is read as help while they're off (D98)."""
    lines = HELP_LINES[voice.language]
    groups = [lines.heading]
    for group, words in HELP_GROUPS:
        if group is HelpGroup.REPORT and not is_reports_on:
            continue
        groups.append(_group(lines, group, words, voice))
    return "\n\n".join(groups)


def _group(lines: HelpLines, group: HelpGroup, words: tuple[Word, ...], voice: Voice) -> str:
    rows = [f"*{lines.titles[group]}*"]
    example = lines.examples.get(group)
    if example is not None:
        rows.append(example)
    rows.extend(_word_row(lines, word, voice) for word in words)
    return "\n".join(rows)


def _word_row(lines: HelpLines, word: Word, voice: Voice) -> str:
    """ "• *web* · */web*: what it does". The web's row follows bug 62's rule: a link for
    someone it can give one to, email sign-in for someone with an email (D87), and for
    anyone else no word at all, only that the web needs Telegram (D89)."""
    if word is not Word.WEB or voice.has_web_link:
        return f"• {_names(word, voice)}: {lines.describe[word]}"
    if voice.has_email:
        return f"• {_names(word, voice)}: {lines.web_by_email}"
    return f"• {lines.web_needs_telegram}"


def _names(word: Word, voice: Voice) -> str:
    """The word in the person's language, then its Telegram slash forms, each in bold."""
    spellings = WORDS[word][voice.language]
    first = spellings[0]
    slashes = [each for each in spellings[1:] if each.startswith(SLASH)]
    return " · ".join(f"*{each}*" for each in [first, *slashes])
