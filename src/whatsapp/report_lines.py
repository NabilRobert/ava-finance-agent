"""WhatsApp's own words for "lapor" (D98): the typed answers that stand in for /lapor's
buttons. Everything else a report says comes from the bot's lines (bot/report_lines.py),
so Telegram and WhatsApp read alike. One record per language, every field filled.
"""

from dataclasses import dataclass

from bot.language import Language


@dataclass(frozen=True)
class WhatsAppReportLines:
    pick_kind: str  # {bug} {idea} {cancel}: the kinds by number
    how_to_send: str  # {yes} {cancel}
    gone: str  # {report}: nothing waits, or reports were switched off meanwhile
    help_line: str  # {report}: the line /help adds while reports are on


EN = WhatsAppReportLines(
    pick_kind="Reply 1 for a {bug}, 2 for an {idea}, or {cancel}.",
    how_to_send="Reply {yes} to send it, or {cancel}.",
    gone="This one isn't waiting any more. Send {report} to start again.",
    help_line="Send {report} to report a problem or suggest an idea.",
)
ID = WhatsAppReportLines(
    pick_kind="Balas 1 untuk {bug}, 2 untuk {idea}, atau {cancel}.",
    how_to_send="Balas {yes} untuk mengirim, atau {cancel}.",
    gone="Yang ini sudah tidak menunggu. Kirim {report} untuk mulai lagi.",
    help_line="Kirim {report} untuk melaporkan masalah atau mengusulkan ide.",
)
JA = WhatsAppReportLines(
    pick_kind="{bug}は1、{idea}は2と返信してください。やめるときは{cancel}。",
    how_to_send="送るには{yes}、やめるには{cancel}と返信してください。",
    gone="これはもう待っていません。もう一度始めるには{report}と送ってください。",
    help_line="問題の報告やアイデアの提案は{report}と送ってください。",
)

REPORT_LINES: dict[Language, WhatsAppReportLines] = {"en": EN, "id": ID, "ja": JA}
