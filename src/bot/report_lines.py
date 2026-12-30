"""What the chats say about reports and ideas (D98), in English, Indonesian and Japanese.

The bot's /lapor reads them, and so does WhatsApp's "lapor", which adds only its own typed
answers (whatsapp/report_lines.py). The fixed replies are here once, keyed by Ava's
ReplyKey, so a reply reads the same on Telegram and WhatsApp. The admin's own reply (D159)
has no line here: it goes as typed. A sign-in code report's decision (D97) adds the admin's
reason under its fixed line; the web's own words are in web/src/i18n/*/reports.ts. One
record per language, every field filled, so a line missing from one fails the type check. A
native Japanese reader should check the ja lines (D41).
"""

from dataclasses import dataclass
from typing import Final

from aiogram.types import User

from ava.request.request_fields import MAX_QUESTION_CHARS
from ava_client.reports import FixedReplyName, RepliedKindName, ReplyKeyName
from bot.language import Language, language_of


@dataclass(frozen=True)
class ReportLines:
    command: str  # the /lapor entry in Telegram's command list
    ask_kind: str
    bug: str  # the button
    idea: str
    bug_name: str  # the kind as a reply's heading names it
    idea_name: str
    code_name: str  # a sign-in code report (D97), sent from the code email
    send: str  # the button that sends
    cancel: str  # the button that drops it
    ask_bug: str  # {limit}
    ask_idea: str  # {limit}
    too_long: str  # {limit}
    confirm: str  # {text}: the report as it will be sent
    sent: str  # the fixed acknowledgement
    cancelled: str
    daily_limit: str  # {limit}
    gone: str  # a button from a report that no longer waits
    still_waiting: str  # a complaint while a report waits for Send (bug 257)
    reply_heading: str  # {kind} {reference}: over a reply
    reason_line: str  # {reason}: the admin's own words under a code report's decision
    replies: dict[FixedReplyName, str]

    def kind_name(self, kind: RepliedKindName) -> str:
        names: dict[RepliedKindName, str] = {
            "bug": self.bug_name,
            "idea": self.idea_name,
            "code": self.code_name,
        }
        return names[kind]


EN_STILL_WAITING: Final = (
    "Sorry about that, and thanks for telling us. Your report above is still waiting: "
    "press “✅ Send” under it and Yosan's operator reads it."
)

EN = ReportLines(
    command="Report a problem or suggest an idea",
    ask_kind="Do you want to report a problem or suggest an idea?",
    bug="🐞 Problem",
    idea="💡 Idea",
    bug_name="problem report",
    idea_name="idea",
    code_name="report about a sign-in code",
    send="✅ Send",
    cancel="✖️ Cancel",
    ask_bug="Tell us what went wrong: what you did, and what happened. (Up to {limit} characters.)",
    ask_idea="Tell us your idea: what you'd like Yosan to do. (Up to {limit} characters.)",
    too_long="That's too long: up to {limit} characters. Try a shorter one.",
    confirm="Send this to the Yosan team?\n\n{text}",
    sent="Thanks, we got it.",
    cancelled="OK, nothing was sent.",
    daily_limit="You've sent {limit} today. You can send more tomorrow.",
    gone="This one isn't waiting any more. Type /lapor to start again.",
    still_waiting=EN_STILL_WAITING,
    reply_heading="💬 About your {kind} #{reference}:",
    reason_line="Reason: {reason}",
    replies={
        "fixed": "Fixed: the problem you reported is fixed. Thanks for telling us.",
        "already_known": "Already known: we know about this one and are working on it.",
        "works_as_intended": "This is how Yosan is meant to work for now. Thanks for checking.",
        "planned": "Planned: we'll build this. Thanks for the idea.",
        "not_planned": "Not planned for now: thanks, but we won't build this soon.",
        "need_detail": (
            "We need a bit more detail. Please send a new report saying what you did and "
            "what you saw."
        ),
        "approved": "Approved: sign-in codes to your email stay paused for the full day.",
        "rejected": "Not approved: sign-in codes to your email work again now.",
    },
)

ID = ReportLines(
    command="Laporkan masalah atau usulkan ide",
    ask_kind="Mau melaporkan masalah atau mengusulkan ide?",
    bug="🐞 Masalah",
    idea="💡 Ide",
    bug_name="laporan masalah",
    idea_name="ide",
    code_name="laporan kode masuk",
    send="✅ Kirim",
    cancel="✖️ Batal",
    ask_bug=(
        "Ceritakan masalahnya: apa yang kamu lakukan, dan apa yang terjadi. "
        "(Maksimal {limit} karakter.)"
    ),
    ask_idea="Ceritakan idemu: apa yang ingin Yosan lakukan. (Maksimal {limit} karakter.)",
    too_long="Terlalu panjang: maksimal {limit} karakter. Coba persingkat.",
    confirm="Kirim ini ke tim Yosan?\n\n{text}",
    sent="Terima kasih, sudah kami terima.",
    cancelled="Oke, tidak ada yang dikirim.",
    daily_limit="Kamu sudah mengirim {limit} hari ini. Besok bisa kirim lagi.",
    gone="Yang ini sudah tidak menunggu. Ketik /lapor untuk mulai lagi.",
    still_waiting=(
        "Maaf, ya, dan terima kasih sudah memberi tahu. Laporanmu di atas masih menunggu: "
        "tekan “✅ Kirim” di bawahnya, dan pengelola Yosan membacanya."
    ),
    reply_heading="💬 Tentang {kind} darimu #{reference}:",
    reason_line="Alasan: {reason}",
    replies={
        "fixed": (
            "Sudah diperbaiki: masalah yang kamu laporkan sudah beres. "
            "Terima kasih sudah memberi tahu."
        ),
        "already_known": "Sudah kami ketahui: kami sedang menanganinya.",
        "works_as_intended": (
            "Untuk saat ini Yosan memang bekerja seperti itu. Terima kasih sudah mengecek."
        ),
        "planned": "Direncanakan: kami akan membuatnya. Terima kasih atas idenya.",
        "not_planned": (
            "Belum direncanakan: terima kasih, tapi belum akan kami buat dalam waktu dekat."
        ),
        "need_detail": (
            "Kami perlu sedikit detail lagi. Kirim laporan baru yang menyebutkan apa yang kamu "
            "lakukan dan apa yang kamu lihat."
        ),
        "approved": "Disetujui: kode masuk ke emailmu tetap dihentikan selama sehari penuh.",
        "rejected": "Tidak disetujui: kode masuk ke emailmu bisa dipakai lagi sekarang.",
    },
)

JA = ReportLines(
    command="問題の報告やアイデアの提案",
    ask_kind="問題を報告しますか、それともアイデアを提案しますか？",
    bug="🐞 問題",
    idea="💡 アイデア",
    bug_name="問題の報告",
    idea_name="アイデア",
    code_name="ログインコードの報告",
    send="✅ 送信",
    cancel="✖️ キャンセル",
    ask_bug="何が起きたか教えてください：何をして、どうなったか。（{limit}文字まで）",
    ask_idea="アイデアを教えてください：Yosanにしてほしいこと。（{limit}文字まで）",
    too_long="長すぎます：{limit}文字までです。短くしてください。",
    confirm="これをYosanチームに送りますか？\n\n{text}",
    sent="ありがとうございます。受け取りました。",
    cancelled="わかりました。何も送っていません。",
    daily_limit="今日はすでに{limit}件送っています。明日また送れます。",
    gone="これはもう待っていません。/lapor でもう一度始めてください。",
    still_waiting=EN_STILL_WAITING,  # Japanese is off: new lines are English and Indonesian
    reply_heading="💬 あなたの{kind} #{reference} について：",
    reason_line="理由：{reason}",
    replies={
        "fixed": "修正しました：ご報告の問題は直りました。教えていただきありがとうございます。",
        "already_known": "把握しています：この件は対応中です。",
        "works_as_intended": (
            "現在のYosanはこのように動く仕様です。確認していただきありがとうございます。"
        ),
        "planned": "予定しています：作ります。アイデアをありがとうございます。",
        "not_planned": (
            "今のところ予定はありません：ありがとうございます。ただ、すぐには作りません。"
        ),
        "need_detail": (
            "もう少し詳しく教えてください。何をして、何が見えたかを書いて、新しく報告を送ってください。"
        ),
        "approved": "承認しました：メールへのログインコードは丸1日停止したままです。",
        "rejected": "承認しませんでした：メールへのログインコードは今から再び使えます。",
    },
)

REPORT_LINES: dict[Language, ReportLines] = {"en": EN, "id": ID, "ja": JA}


def report_lines_for(who: User | None) -> ReportLines:
    """The lines in this person's Telegram language."""
    return REPORT_LINES[language_of(who)]


def too_long_line(text: str, limit: int, lines: ReportLines) -> str | None:
    """The "too long" line naming `limit`; None when `text` fits. Both chats say it."""
    if len(text) <= limit:
        return None
    return lines.too_long.format(limit=limit)


def question_too_long(question: str, lines: ReportLines) -> str | None:
    """Past MAX_QUESTION_CHARS Ava's Ask refuses a question with a 422, and the person would
    hear only "try again", so both chats say it is too long first (bug hunt 115, bug 127)."""
    return too_long_line(question, MAX_QUESTION_CHARS, lines)


def report_lines_in(language: str | None) -> ReportLines:
    """The lines for a language Ava stored; English for one it didn't or doesn't know."""
    for known, lines in REPORT_LINES.items():
        if language == known:
            return lines
    return EN


def reply_notice(
    lines: ReportLines,
    reference: str,
    kind: RepliedKindName,
    reply: ReplyKeyName,
    reason: str | None,
) -> str:
    """A reply as the person reads it, under the kind and reference it answers. A fixed reply
    has the admin's reason under it when there is one (a code report's decision, D97); the
    admin's own reply (D159) is `reason` alone, as typed."""
    heading = lines.reply_heading.format(kind=lines.kind_name(kind), reference=reference)
    if reply == "custom":
        return f"{heading}\n{reason or ''}"  # never None: Ava refuses this reply without words
    notice = f"{heading}\n{lines.replies[reply]}"
    if reason is None:
        return notice
    return f"{notice}\n{lines.reason_line.format(reason=reason)}"
