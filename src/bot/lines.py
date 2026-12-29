"""Every line the bot says to a person, as one record per language (D41).

`replies.lines_for(language)` picks the record for Telegram's language for the
person (bot/language.py): English, Indonesian or Japanese. Each language is one
module (`lines_en.py`, `lines_id.py`, `lines_ja.py`) filling every field, so a
line missing from one of them fails the type check. Lines with `{slots}` are
filled in by the functions in replies.py. What the admin is told stays English
and lives in replies.py.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Lines:
    greeting: str  # the welcome's bold first line
    welcome: str
    # People not yet let in get these fixed lines and nothing else: no call to the model,
    # and after a few messages not even these (newcomer_limit.py).
    still_waiting: str
    # The admin froze the account at the person's request (D102, agreement v8's pause): the
    # reply to anything that would record or ask, and the notice when it starts.
    frozen: str
    unfrozen: str  # the notice when the Freeze ends
    # The commands Telegram suggests when someone types "/", set when the bot starts.
    commands: tuple[tuple[str, str], ...]
    help_intro: str
    slow_down: str  # rate_limited (D38)
    other_language: str  # unsupported_language: a question in another language (D41)
    questions_tomorrow: str  # budget_exhausted: today's slice of the month is used (D65)
    # The plan's AI questions are used (D129): {day} they come back, and the plan word shows
    # the plan and the others (D147). Never a word on paying: the plan's answer says that.
    question_limit: str  # {day}
    photo_limit: str  # {day}: the entry saved, its photo not kept, as the month's are used
    signin_link: str  # {link} {code}
    copy_code: str  # the button that copies the /web code
    connect_whatsapp_button: str  # under /web's link, while WhatsApp is on (D71)
    whatsapp_code: str  # {code} {minutes} {link}
    whatsapp_off: str
    # Under /help and /web while Yosan has a WhatsApp number (bot/whatsapp_connect.py).
    whatsapp_too: str  # {link}: Yosan's chat, nothing typed
    whatsapp_connect_first_help: str  # not connected yet: how to, from /help
    whatsapp_connect_first_web: str  # not connected yet: the button under /web
    join_requested: str
    already_member: str
    invites_off: str  # the link's business was made since plans started (D131)
    invite_invalid: str
    sensitive: str
    foreign_currency: str
    unclear_currency: str  # rupiah or yen? (D39)
    unreadable: str
    photo_needs_caption: str
    choose_category: str
    ask_amount: str
    amount_not_read: str
    ask_name: str
    # D112: what a bare amount ("25rb") is asked. {amount} as typed; {name} and {example}
    # in bold, the example name alone and with the amount (replies.name_question).
    bare_amount_question: str  # {amount} {name} {example}
    example_name: str  # a name to show in bare_amount_question: "kopi"
    name_wait_cancelled: str  # after "batal" while a bare amount waits for its name
    name_not_read: str  # {max_chars}
    draft_gone: str
    already_saved: str
    already_discarded: str
    answer_failed: str
    # The model provider refused for spend or credit (D115): never blames the person, never money.
    provider_resting: str
    answer_cut: str  # under an answer's box cut to fit one Telegram message
    answer_rated: str  # the toast after 👍 or 👎 (A7)
    rating_failed: str  # it didn't reach Yosan: trying again may work
    rating_gone: str  # Yosan has no such answer of theirs any more: trying again can't (bug 150)
    delete_question: str  # bold, above delete_note
    delete_note: str
    delete_keeps_payments: str  # only for someone who paid (D145)
    delete_not_done: str
    undone: str
    nothing_to_undo: str
    new_topic: str
    deletion_pending: str  # {day}
    # A draft card and what became of it (bot/layout.py lays them out).
    spent: str
    income: str
    save_question: str
    which_amount: str  # {name}
    saved_heading: str
    saved_with_photo_heading: str
    # The entry saved, its photo refused or lost (D68). Never "send it again": a bot photo
    # always starts a new draft, so re-sending would record the spending twice.
    photo_not_kept: str
    already_saved_heading: str
    not_saved_heading: str
    # A day on a card: date_pattern with {weekday} {day} {month}, from these names.
    date_pattern: str
    # A day in the figures box, short to leave room for names: {day} and {month}.
    short_date_pattern: str
    short_date_with_year_pattern: str  # the same with {year}, for a day in another year
    # The figures block's column headers, over a list of entries (bot/figures.py).
    entry_header: str
    date_header: str
    amount_header: str
    weekdays: tuple[str, str, str, str, str, str, str]  # Monday first
    months: tuple[str, str, str, str, str, str, str, str, str, str, str, str]
    # "25rb" from someone whose home is yen: read as rupiah, said under the draft (D39).
    implied_rupiah: str
    # The first setup after approval (D43, bot/setup.py): language, home currency (D39), the
    # daily summary's time and the time zone, one question per step, each with "Later".
    setup_language_question: str
    home_currency_question: str
    rupiah_button: str
    yen_button: str
    setup_time_question: str
    setup_off_button: str
    setup_zone_question: str
    setup_later_button: str
    setup_done: str
    setup_skipped: str
    # The daily summary (D42), laid out by bot/daily_summary.py.
    summary_yesterday: str  # the heading for a time before noon
    summary_today: str  # the heading for a time from noon on
    summary_entries: str
    summary_top: str
    summary_nothing: str  # a day with no entries: a short nudge
    summary_footer: str
    summary_off: str
    summary_on: str  # {time}
    summary_usage: str
    # The admin fixed a saved entry (D33 addendum, agreement v4), laid out by bot/fix_notice.py.
    fix_heading: str  # {name}
    fix_fields: tuple[tuple[str, str], ...]  # each fixable field and what it's called
    # Buttons.
    save_button: str
    amount_button: str
    category_button: str
    name_button: str
    discard_button: str
    delete_button: str
    keep_button: str
