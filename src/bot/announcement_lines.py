"""An announcement as a chat message (D142): the admin's title in bold, then their words, on
Telegram and WhatsApp alike, exactly as the Pengumuman page's preview shows it. Sent as
entities, not HTML, so the admin's text needs no escaping."""

from aiogram.utils.formatting import Bold, Text


def announcement_message(title: str, body: str) -> Text:
    return Text(Bold(title), "\n\n", body)
