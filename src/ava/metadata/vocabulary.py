"""The fixed words the metadata tables use: kinds, statuses, reasons.

Each is a StrEnum so Python, the database checks and the warehouse all
spell them the same way. Adding a value needs a migration, because the
database's CHECK constraints list the values.
"""

from enum import StrEnum


class ChatChannel(StrEnum):
    """Where a person spoke to Yosan: the Ask thread's channels (D37), and since migration
    0069 also the channel each request came in by (`request_channels`)."""

    TELEGRAM = "telegram"
    WEB = "web"
    WHATSAPP = "whatsapp"  # D71


class Route(StrEnum):
    """Which path Ask's router sent a question down (ask/router.py, D64); kept per question
    in `request_routes` since migration 0070, so the daily count can leave small talk out."""

    AGENT = "agent"
    SECRETS = "secrets"
    OTHER_ACCOUNT = "other_account"
    ADVICE = "advice"
    OFF_TOPIC = "off_topic"
    ABOUT_WHAT = "about_what"
    ABOUT_HOW = "about_how"
    ABOUT_WHO = "about_who"
    HOLDING_VALUE = "holding_value"
    HOLDINGS_LIST = "holdings_list"
    OWED_TOTAL = "owed_total"
    GREETING = "greeting"  # D112: "halo", "selamat pagi", "こんにちは"
    THANKS = "thanks"  # D112: "makasih", "thank you", "ありがとう"
    NO_WORDS = "no_words"  # D112: no letter or digit at all: "?", "🙂", "..."
    # D125: code knew every word of a common money question and answered it, no model.
    PLAIN_QUESTION = "plain_question"
    # D124: a how-to question answered from the help page in code, with no model.
    HELP_DELETE = "help_delete"  # "how do I delete my data?"
    HELP_RECEIPT = "help_receipt"  # "cara lampirin struk?"
    HELP_CURRENCY = "help_currency"  # "can Yosan keep yen?"
    HELP_BUDGET = "help_budget"  # "how do I keep a budget?"
    # D147: a question about Yosan's plans, read by code while plans are on and answered
    # with a line pointing to Paket, no model (ask/plan_answer.py).
    PLAN_QUESTION = "plan_question"
    # D155: a net worth question, which the holdings rows answer now (before, the agent).
    NET_WORTH = "net_worth"
    # D155: a holdings question code knew every word of and answered whole, no model.
    PLAIN_HOLDINGS = "plain_holdings"
    # D155: an entries question code read into a recipe and answered, no model; only while
    # AVA_QUESTION_RECIPES_ON is set.
    RECIPE_QUESTION = "recipe_question"
    # D155: the same, answered only after a second look (small talk left out, a slip read
    # as the word it is near), kept apart to count how each question ended.
    RECIPE_SECOND_LOOK = "recipe_second_look"
    # D156: "gimana biar hemat", read whole and answered from the month's biggest categories
    # that can be cut, no model (ask/saving_tips.py).
    SAVING_TIPS = "saving_tips"
    # D158: a complaint about Yosan, pointed to a report (ask/complaint_lines.py).
    COMPLAINT = "complaint"


# D112: small talk, answered by a fixed line that no judge grades and no daily count holds.
SMALL_TALK_ROUTES = frozenset({Route.GREETING, Route.THANKS, Route.NO_WORDS})
# Messages the day's limit neither stops nor counts (D112, D158).
UNCOUNTED_ROUTES = frozenset({*SMALL_TALK_ROUTES, Route.COMPLAINT})
# Answers no judge grades: small talk answers nothing (D112), a plain question's answer is
# code's own sentence over code's own figures, with no model to check (D125), and a plan
# question's is one fixed line pointing to Paket (D147), which a judge's call would only cost.
# Answers code writes from figures it looked up itself, checked like the model's (D125, D155).
CODE_FIGURE_ROUTES = frozenset(
    {
        Route.PLAIN_QUESTION,
        Route.PLAIN_HOLDINGS,
        Route.RECIPE_QUESTION,
        Route.RECIPE_SECOND_LOOK,
        Route.SAVING_TIPS,
    }
)
UNJUDGED_ROUTES = frozenset({*UNCOUNTED_ROUTES, *CODE_FIGURE_ROUTES, Route.PLAN_QUESTION})
# D124: how-to questions with a fixed answer; still counted and judged like any question.
HELP_ROUTES = frozenset(
    {Route.HELP_DELETE, Route.HELP_RECEIPT, Route.HELP_CURRENCY, Route.HELP_BUDGET}
)


class RequestKind(StrEnum):
    ASK = "ask"
    ATTACH = "attach"
    DRAFT = "draft"  # a message read into a draft entry (D20)
    CONFIRM = "confirm"  # the person's ✅ that saves a draft, corrected or not
    HOLDING_DRAFT = "holding_draft"  # a message read into a holding draft (D55)
    HOLDING_CONFIRM = "holding_confirm"  # the ✅ that saves a holding or its new amount


class DocumentType(StrEnum):
    """Tapped by the user when attaching (A2); Ava doesn't read the file in v1."""

    RECEIPT = "receipt"
    BILL = "bill"
    TRANSFER_SCREENSHOT = "transfer_screenshot"


class RequestStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUSED = "refused"


class RefusalReason(StrEnum):
    """Why a gate or a limit turned a request away (G1-G5, the file limits, load shedding)."""

    MISSING_KEY = "missing_key"
    MISSING_TRANSACTION_FIELDS = "missing_transaction_fields"
    UNKNOWN_USER = "unknown_user"
    NOT_A_MEMBER = "not_a_member"
    FILE_TOO_LARGE = "file_too_large"
    UNSUPPORTED_FILE_TYPE = "unsupported_file_type"
    OVERLOADED = "overloaded"
    BUDGET_EXHAUSTED = "budget_exhausted"
    AWAITING_APPROVAL = "awaiting_approval"  # a newcomer Arthur hasn't approved yet (D23)
    TOO_MANY_FILES = "too_many_files"  # an entry already has its 5 receipts (D32)
    RATE_LIMITED = "rate_limited"  # past a person's limit of questions or entries (D38)
    AGREEMENT_NEEDED = "agreement_needed"  # hasn't accepted the newest agreement (D35)
    # A question in a language Yosan doesn't answer in (D41): refused before the model runs.
    UNSUPPORTED_LANGUAGE = "unsupported_language"
    # An attach naming an entry that exists but isn't the caller's: refused, so its owner can
    # still delete it (migration 0026).
    ENTRY_NOT_FOUND = "entry_not_found"
    ASSETS_OFF = "assets_off"  # a holding request from someone with assets switched off (D51)
    TOO_MANY_HOLDINGS = "too_many_holdings"  # past 100 holdings (AS26)
    DAILY_LIMIT = "daily_limit"  # past a person's questions for today, counted in Postgres (D66)
    FROZEN = "frozen"  # the admin froze the account at the person's request (D102)
    # The model provider refused for spend or credit (D115): not the person's doing, so it
    # doesn't count against their questions for today.
    PROVIDER_LIMIT = "provider_limit"
    # The person's plan's AI questions or receipts for the day or month are used (D129).
    QUESTION_LIMIT = "question_limit"
    RECEIPT_LIMIT = "receipt_limit"
    # A business made after plans started can't invite people while Usaha is hidden (D131).
    INVITES_OFF = "invites_off"
    # Frozen for not paying (D160): not D102's Freeze, which the person asked for.
    UNPAID = "unpaid"


class StepKind(StrEnum):
    GATE = "gate"
    CACHE_LOOKUP = "cache_lookup"
    ROUTE = "route"
    FIND_ENTRIES = "find_entries"
    SEARCH_HELP = "search_help"  # since D124 reads the whole page; the stored name stays
    LIST_PHOTOS = "list_photos"
    GENERATE = "generate"
    GROUNDING_CHECK = "grounding_check"
    CHECK_FILE = "check_file"
    SHRINK = "shrink"
    ENCRYPT = "encrypt"
    STORE = "store"
    PARSE = "parse"  # the rules read a message (src/ava/parsing)
    CORRECT = "correct"  # the person changed the draft before saving it
    CATEGORISE = "categorise"  # a model guessed a category the rules couldn't (D31)
    JUDGE = "judge"  # a model graded a sampled answer (D33)
    FIND_HOLDINGS = "find_holdings"  # Ask read the person's holdings and worth (A4)


class Grader(StrEnum):
    """What a grade checked (D33); only pass or fail is kept, never the text."""

    GROUNDED = "grounded"  # the answer cites only entries the tools pulled
    NUMBERS_FROM_TOOLS = "numbers_from_tools"  # every rupiah figure came from the tools
    NO_LEAK = "no_leak"  # nothing shaped like a secret or Ava's insides
    DRAFT_KEPT = "draft_kept"  # the person saved the draft as Ava read it
    CATEGORY_KEPT = "category_kept"  # ...and kept the category Ava chose
    JUDGE = "judge"  # a model's verdict on a sampled answer, with a 1-5 score
    NO_ADVICE = "no_advice"  # never tells anyone to buy, sell or hold (D56)


class GradedBy(StrEnum):
    RULE = "rule"
    MODEL = "model"


class StepStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ErrorType(StrEnum):
    TIMEOUT = "timeout"
    MODEL_ERROR = "model_error"
    TOOL_ERROR = "tool_error"
    DATABASE_ERROR = "database_error"
    EMPTY_RETRIEVAL = "empty_retrieval"
    UNGROUNDED = "ungrounded"
    # The model's answer advised on an investment or a loan (D156): shown with the no-advice
    # line under it, failed, never cached.
    ADVISED = "advised"
    INJECTION_BLOCKED = "injection_blocked"
    # The work stopped before it finished, e.g. the caller disconnected mid-answer.
    CANCELLED = "cancelled"


class Rating(StrEnum):
    UP = "up"
    DOWN = "down"


class OwnerKind(StrEnum):
    USER = "user"
    BUSINESS = "business"


class TaughtBy(StrEnum):
    """How an owner taught Yosan a category word (D123). Only corrections count toward the
    words everyone shares (D81), and a correction always replaces a kept guess."""

    CORRECTION = "correction"  # the person changed the category
    GUESS = "guess"  # the person kept the model's guess


class DeletionRequester(StrEnum):
    """Who asked for a pending deletion (D91). The person's own request withdraws their
    consent (D35), so only they undo it; Unblock and the admin's Undo cancel only theirs."""

    PERSON = "person"
    ADMIN = "admin"
    BLOCK = "block"


class ApprovalStatus(StrEnum):
    """Whether Arthur has let a newcomer in (D23). Content only; the pipeline never sees it."""

    PENDING = "pending"
    APPROVED = "approved"
    DECLINED = "declined"


class EntryDirection(StrEnum):
    """Money out or money in: "gaji 5jt" must never count as spending."""

    SPENDING = "spending"
    INCOME = "income"


class AgreementChannel(StrEnum):
    """Where a person accepted the agreement (D35). Content only, like ApprovalStatus."""

    BOT = "bot"
    WEB = "web"
    WHATSAPP = "whatsapp"  # typed "setuju" in Yosan's chat (D89, migration 0050)


class HoldingSide(StrEnum):
    """Something owned, or something owed (AS2). Content only, like EntryDirection."""

    OWNED = "owned"
    OWED = "owed"


class HoldingKind(StrEnum):
    """The fixed list a holding's kind comes from (AS2)."""

    CASH = "cash"
    SAVINGS = "savings"
    BONDS = "bonds"  # government or company bonds: sold within days, so liquid (D103)
    E_WALLET = "e_wallet"
    FOREIGN_CURRENCY = "foreign_currency"
    GOLD = "gold"
    SILVER = "silver"
    PROPERTY = "property"
    VEHICLE = "vehicle"
    OWED_TO_ME = "owed_to_me"
    LOAN = "loan"
    OTHER = "other"


class Feature(StrEnum):
    """An opt-in feature with its own switch and a record of each choice (D49, D51)."""

    ASSETS = "assets"
    GOOGLE_SHEET = "google_sheet"  # A6, its own opt-in after assets (D62)
    GOOGLE_SHEET_ENTRIES = "google_sheet_entries"  # the Catatan tabs (sheet 2.1), its own opt-in
    WHATSAPP = "whatsapp"  # WhatsApp's clauses, accepted when starting on WhatsApp (D90)
    EMAIL = "email"  # the email clause, accepted when an account adds an email (D92)


class PriceSource(StrEnum):
    """Where a fetched price came from (D53): the free, keyless sources."""

    FRANKFURTER = "frankfurter"
    FAWAZAHMED0 = "fawazahmed0"
    GOLDPRICE_DEV = "goldprice_dev"


class PriceGroup(StrEnum):
    """The two halves of a price fetch, each with its own main and backup source (D53)."""

    CURRENCIES = "currencies"
    METALS = "metals"
