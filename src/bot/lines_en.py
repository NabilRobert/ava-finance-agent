"""The bot's lines in English, for everyone whose Telegram isn't Indonesian or Japanese."""

from bot.lines import Lines

EN = Lines(
    greeting="Hi, I'm Yosan.",
    welcome=(
        'Write what you spent the way you\'d tell a friend ("kopi 35rb"), '
        "send a receipt photo with a caption, or ask me about your money.\n"
        "Send /web to use Yosan in your browser.\n\n"
        "Please don't send PINs, passwords or card numbers."
    ),
    still_waiting="You're not verified yet. Please contact the owner to get verified.",
    frozen=(
        "Your account is paused, as you asked: Yosan isn't recording or answering for you. "
        "Your data is kept, and you can still see it, download it or delete it."
    ),
    unfrozen="Your account isn't paused any more: Yosan records and answers for you again.",
    commands=(
        ("start", "Start, or see the welcome again"),
        ("help", "What I can do, and these commands"),
        ("new", "Start a new topic when asking"),
        ("web", "A sign-in link for the web app"),
        ("delete", "Delete everything kept about you"),
        ("undo", "Undo a deletion within 3 days"),
        ("summary", "Daily summary on or off"),
    ),
    help_intro=(
        'Write what you spent the way you\'d tell a friend ("kopi 35rb"), send a receipt '
        "photo with a caption, or ask about your money."
    ),
    slow_down="That's a lot at once. Give it a few minutes and try again.",
    other_language=(
        "I can only answer questions in English, Indonesian or Japanese. "
        "Please ask again in one of them."
    ),
    signin_link=(
        "Here's your sign-in link for Yosan on the web. Open the link, then paste this code. "
        "Both work once, for 5 minutes. This message can't be forwarded: on another device, "
        "send /web from there.\n{link}\n\nCode: {code}"
    ),
    copy_code="Copy code",
    join_requested="Asked to join the business. You can use it as soon as its owner lets you in.",
    connect_whatsapp_button="Connect WhatsApp",
    whatsapp_code=(
        "Open this link on the phone with your WhatsApp and send the message:\n{link}\n\n"
        "Or send HUBUNGKAN {code} to Yosan's number. The code works once, for {minutes} minutes."
    ),
    whatsapp_off="WhatsApp isn't available yet.",
    whatsapp_too="Yosan is on WhatsApp too, with no number to save: {link}",
    whatsapp_connect_first_help=(
        "To use it with this account, connect it first: send /web and tap Connect WhatsApp."
    ),
    whatsapp_connect_first_web=(
        "To use it with this account, connect it first with the button below."
    ),
    already_member="You've already asked to join that business, or you're in it.",
    invites_off=(
        "That business can't take new people yet. Your own entries and questions work as usual."
    ),
    invite_invalid=(
        "That invite link doesn't work any more. Ask the business's owner for a new one."
    ),
    sensitive=(
        "That looks like a card or account number, so I didn't save anything. "
        "Leave it out and try again."
    ),
    foreign_currency=(
        "I read rupiah, and yen in your own notes but not a business's, so I didn't save that."
    ),
    unclear_currency=(
        "I couldn't tell whether that's rupiah or yen, so I didn't save it. "
        "Write Rp or ¥ next to the amount."
    ),
    unreadable="I couldn't read an amount I'm sure of, so I didn't save that. Try \"kopi 35rb\".",
    photo_needs_caption=(
        'Add a caption such as "struk indomaret 85rb" so I know which entry the photo belongs to.'
    ),
    choose_category="Which category? Yosan will remember it for next time.",
    ask_amount='What\'s the right amount? For example "35rb", or "1200" on a yen entry.',
    amount_not_read=(
        'I couldn\'t read that as one amount. Try again, for example "35rb", or "1200" for yen.'
    ),
    ask_name="What should this entry be called?",
    bare_amount_question=(
        "{amount} for what? Reply with its name, for example {name}. Next time you can write "
        "it in one go: {example}"
    ),
    example_name="coffee",
    name_wait_cancelled="Okay, I won't note that amount.",
    name_not_read="Send the name as text, up to {max_chars} characters.",
    draft_gone="That draft is gone. Write the entry again?",
    already_saved="That entry is already saved.",
    already_discarded="That draft was already turned down, so nothing was saved.",
    questions_tomorrow=(
        "That's all the questions I can answer today. Ask me again tomorrow; "
        "your entries still save."
    ),
    question_limit=(
        "That's all the questions I can answer for you for now: they're back on {day}. "
        "Your entries still save, and totals like “this month” still get an answer. "
        "Send “plan” to see your plan and the other plans."
    ),
    photo_limit=(
        "The entry is saved, but this month's receipt photos are used up, so its photo "
        "wasn't kept. Photos are back on {day}."
    ),
    answer_failed="Sorry, I couldn't answer that just now. Please try again later.",
    provider_resting="Yosan is taking a short break from questions. Please try again later.",
    answer_cut="…and more that doesn't fit in one message. Ask about a shorter time to see it all.",
    answer_rated="Thanks, your feedback is saved.",
    rating_failed="Your feedback wasn't saved. Please try again.",
    rating_gone="This answer can't be rated anymore.",
    delete_question="Delete everything Yosan keeps about you?",
    delete_note="You can undo it for 3 days.",
    delete_keeps_payments=(
        "The record of your plan payments stays for 10 years, for the bookkeeping. "
        "The photos of your transfers are deleted."
    ),
    delete_not_done="Nothing was deleted.",
    undone="Undone: your data stays.",
    nothing_to_undo="There's no deletion to undo.",
    new_topic="New topic: I'll answer from here without the earlier questions.",
    deletion_pending=(
        "Yosan stopped using your data. It will be deleted after {day}.\nSend /undo to keep it."
    ),
    spent="Spent",
    income="Income",
    save_question="Save it?",
    which_amount="{name}: which amount did you mean?",
    saved_heading="Saved",
    saved_with_photo_heading="Saved with the photo",
    photo_not_kept=(
        "The entry is saved, but its photo wasn't kept. "
        "You can add it to this entry on the web (/web)."
    ),
    already_saved_heading="Already saved",
    not_saved_heading="Not saved",
    date_pattern="{weekday} {day} {month}",
    short_date_pattern="{day} {month}",
    short_date_with_year_pattern="{day} {month} {year}",
    entry_header="Entry",
    date_header="Date",
    amount_header="Amount",
    weekdays=("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    months=("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    implied_rupiah="Read as rupiah from how you wrote it; for yen, write ¥.",
    setup_language_question=(
        "You're in! Four quick questions to set Yosan up. Which language should I use?"
    ),
    home_currency_question=(
        'Which currency do you spend in? Plain amounts such as "kopi 500" are read in it. '
        "You can change it later on the Account page."
    ),
    rupiah_button="Rupiah (Rp)",
    yen_button="Yen (¥)",
    setup_time_question=(
        "When should the daily summary come? You can pick any time on the Account page."
    ),
    setup_off_button="No summary",
    setup_zone_question="Which time zone are you in?",
    setup_later_button="Later",
    setup_done=(
        "All set. You can change any of this on the Account page. Now tell me "
        'what you spent, like "kopi 25rb".'
    ),
    setup_skipped=(
        "No problem: Yosan keeps its defaults. You can change them any time on the Account page."
    ),
    save_button="✅ Save",
    amount_button="Change amount",
    category_button="Change category",
    name_button="Change name",
    discard_button="Don't save",
    delete_button="Delete my data",
    keep_button="Keep it",
    summary_yesterday="Yesterday",
    summary_today="Today so far",
    summary_entries="Entries",
    summary_top="Top spending",
    summary_nothing=(
        'Nothing noted. Write what you spent the way you\'d tell a friend, like "kopi 35rb".'
    ),
    summary_footer="/summary off stops these. Change the time on the Account page.",
    summary_off="Daily summary off. /summary on turns it back on.",
    summary_on="Daily summary on, every day at {time}. Change the time on the Account page.",
    summary_usage=(
        "/summary on or /summary off: your day in numbers, every day at "
        "the time you pick on the Account page."
    ),
    fix_heading='🛠 The admin fixed your entry "{name}":',
    fix_fields=(
        ("transaction_name", "name"),
        ("amount_minor", "amount"),
        ("category", "category"),
        ("occurred_on", "date"),
        ("occurred_time", "time"),
    ),
)
