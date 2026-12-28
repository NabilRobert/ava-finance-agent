"""Ava's user agreement (D35): its versions, and its text with the operator filled in.

A person accepts the agreement before Ava keeps anything about them. Each version
has a number and says whether it needs fresh acceptance. From v5 the text itself says
when (D49): a new kind of data, a new recipient, a new operator or country does; any
other change is announced once (What's new, a bot message) and marked
`needs_acceptance=False`; a feature that uses data in a new way ships switched off. A
person is let in when they accepted the newest version that needs acceptance, or a later one.

The texts live beside this file, one Markdown file per version and language
(`texts/v1.id.md`). Indonesian is binding; English and Japanese (from version 2, D41)
are translations, and a new translation is not a new version. The
operator's name and contact come from the server's settings, never the repo.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

TEXTS_DIR = Path(__file__).parent / "texts"
Language = Literal["id", "en", "ja"]
OPERATOR_NAME_SLOT = "{operator_name}"
OPERATOR_CONTACT_SLOT = "{operator_contact}"


@dataclass(frozen=True)
class AgreementVersion:
    number: int
    needs_acceptance: bool  # False for a correction that changes no data use


def told_version(versions: tuple[AgreementVersion, ...]) -> int:
    """The newest version people already in are told about instead of asked to accept."""
    return max(version.number for version in versions if not version.needs_acceptance)


def required_version(versions: tuple[AgreementVersion, ...]) -> int:
    """The newest version a person must have accepted (or something later) to be let in."""
    needing_acceptance = [version.number for version in versions if version.needs_acceptance]
    return max(needing_acceptance)


# Oldest first. A new version is a new pair of text files and one line here.
VERSIONS = (
    AgreementVersion(1, needs_acceptance=True),
    AgreementVersion(2, needs_acceptance=True),  # Ava renamed Yosan (D40)
    # The admin page shows messages, replies and entries, to fix problems (D33, 2026-12-08).
    AgreementVersion(3, needs_acceptance=True),
    # The admin may fix a saved entry's fields, and the person is told each time (D33).
    AgreementVersion(4, needs_acceptance=True),
    # The operator sees each person's Telegram name and @username, not only while they wait
    # (D48); the model's category guess is stated; and the change rules (D49): only a new kind
    # of data, a new recipient, operator or country needs acceptance again.
    AgreementVersion(5, needs_acceptance=True),
    # A correction (D49): SumoPod stopped offering gpt-5-mini, so the text names "a GPT model
    # from OpenAI" instead. Same recipient, same data: announced, not accepted again.
    AgreementVersion(6, needs_acceptance=False),
    # WhatsApp joins (D89, D90): its id and phone, and Meta carrying messages. Only people who
    # use WhatsApp give that data, and they accept WhatsApp's clauses when they start there,
    # so nobody on Telegram or the web is asked again. Also the blocked list's fingerprints,
    # and no /undo for a blocked person (D91). Text approved 2026-12-20.
    AgreementVersion(7, needs_acceptance=False),
    # Email on the web (D94, D99): signing up with an email, the welcome email, the 7-day
    # clean-up, Cloudflare Turnstile, code reports (D97, D98), the protections, more rights, and
    # disputes in Jakarta. All of it is new only for someone who uses an email or sends a
    # report, and they accept it then, so nobody already in is asked again (D100).
    AgreementVersion(8, needs_acceptance=False),
    # A correction (D121, bug 137): v1 to v8 said a deletion makes backup copies unreadable,
    # since the key is destroyed. A backup holds the wrapped keys and the plain ledger columns
    # until it expires, so v9 says what is true: encrypted backups may hold a copy for up to 7
    # days, only the operator can open them, and a restore deletes the data again. It also says
    # how long drafts stay, what assets keep and that a deleted account's random id stays. No
    # new data or recipient, so nobody is asked again.
    AgreementVersion(9, needs_acceptance=False),
    # Two sentences (D126): asset drafts now go after 7 days like entry drafts (D127), and
    # what Yosan learns from a name saved with the model's category is kept, like taught
    # words (D123). Neither is a new kind of data or a new recipient, so nobody is asked again.
    AgreementVersion(10, needs_acceptance=False),
    # Paid plans (D139): payments, proofs of transfer and a username are new kinds of data, a
    # payment's record outlives the account, and the email address is used for payment news.
    AgreementVersion(11, needs_acceptance=True),
)
CURRENT_VERSION = VERSIONS[-1].number
REQUIRED_VERSION = required_version(VERSIONS)
NAMES_SHOWN_FROM_VERSION = 5  # from here a person's name may show to the admin (D48)
# Version 10 keeps the address for sign-in codes and one welcome; from 11 it also gets plan
# reminders and payment news (D139). Emails before then would break its promise.
PLAN_EMAILS_FROM_VERSION = 11
# From 11 the operator sees the person's Yosan username too (D144); their Telegram name and
# @username stay from NAMES_SHOWN_FROM_VERSION.
USERNAMES_SHOWN_FROM_VERSION = 11
# From 11 a Yosan username is required, so the chats ask for one only after it (D144).
USERNAMES_ASKED_FROM_VERSION = 11


class OperatorNotSetError(RuntimeError):
    pass


def agreement_text(
    language: Language, operator_name: str | None, operator_contact: str | None
) -> str:
    """The current version's text in this language, naming the operator.

    Refuses while the operator is unset: an agreement that names nobody can't be
    consented to under UU PDP.
    """
    if not operator_name or not operator_contact:
        raise OperatorNotSetError(
            "AVA_OPERATOR_NAME and AVA_OPERATOR_CONTACT are not set: add them to .env "
            "so the agreement can say who is responsible for the data"
        )
    template = (TEXTS_DIR / f"v{CURRENT_VERSION}.{language}.md").read_text(encoding="utf-8")
    return template.replace(OPERATOR_NAME_SLOT, operator_name).replace(
        OPERATOR_CONTACT_SLOT, operator_contact
    )
