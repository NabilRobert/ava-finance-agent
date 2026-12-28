"""What both chats say about a Yosan username (D144), in Indonesian, English and Japanese,
word for word as the usernames design gives them.

The word is "username" in every language (ava/parsing/username_words.py). `{suggestion}` and
`{username}` are names Ava gave or the person typed; `{min}` `{max}` the length rule's ends;
`{count}` `{days}` the change limit; `{day}` a date written out. The web says the same in its
own words (web/src/i18n/*/username.ts).
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language


@dataclass(frozen=True)
class UsernameLines:
    notice: str  # {suggestion}: the first time they're asked, and the word alone without one
    reminder: str  # {suggestion}: a week after, while they have none
    use_button: str  # {suggestion}: Telegram's button under either
    set: str  # {username}
    yours: str  # {username}: the word alone, or an old button tapped after one was set
    taken: str  # {username} {suggestion}
    format_rule: str  # {min} {max} {suggestion}
    refused: str  # {suggestion}
    change_limit: str  # {count} {days} {day}


USERNAME_LINES: Final[dict[Language, UsernameLines]] = {
    "id": UsernameLines(
        notice="Yosan sekarang memakai username, agar admin bisa mengenalimu. Pilih punyamu "
        "dengan mengetik: username {suggestion}\nCatatanmu tetap jalan seperti biasa.",
        reminder="Pengingat: kamu belum memilih username. Ketik: username {suggestion}",
        use_button="Pakai {suggestion}",
        set="✅ Username-mu sekarang {username}.",
        yours="Username-mu: {username}. Untuk mengganti, ketik: username nama_baru",
        taken="{username} sudah dipakai. Coba {suggestion}: ketik username {suggestion}",
        format_rule="Username harus {min}\N{EN DASH}{max} karakter: huruf kecil, angka, titik "
        "atau garis bawah, diawali huruf. Contoh: username {suggestion}",
        refused="Username itu tidak bisa dipakai. Coba {suggestion}.",
        change_limit="Username sudah diganti {count} kali dalam {days} hari. Kamu bisa "
        "menggantinya lagi mulai {day}.",
    ),
    "en": UsernameLines(
        notice="Yosan now uses usernames, so its admin can recognise you. Choose yours by "
        "sending: username {suggestion}\nYour records keep working as usual.",
        reminder="A reminder: you haven't chosen a username yet. Send: username {suggestion}",
        use_button="Use {suggestion}",
        set="✅ Your username is now {username}.",
        yours="Your username: {username}. To change it, send: username new_name",
        taken="{username} is taken. Try {suggestion}: send username {suggestion}",
        format_rule="A username has {min} to {max} characters: lower-case letters, digits, "
        "dots or underscores, starting with a letter. For example: username {suggestion}",
        refused="That username can't be used. Try {suggestion}.",
        change_limit="You've changed your username {count} times in {days} days. You can "
        "change it again from {day}.",
    ),
    "ja": UsernameLines(
        notice="Yosan にユーザー名ができました。管理者があなたを見分けるために使います。"
        "「username {suggestion}」と送って決めてください。\n記録はこれまでどおり使えます。",
        reminder="リマインダー：ユーザー名がまだ決まっていません。「username {suggestion}」と"
        "送ってください。",
        use_button="{suggestion} にする",
        set="✅ ユーザー名を {username} にしました。",
        yours="あなたのユーザー名：{username}。変更するには「username 新しい名前」と送って"
        "ください。",
        taken="{username} は使われています。「username {suggestion}」はいかがですか。",
        format_rule="ユーザー名は{min}\N{WAVE DASH}{max}文字の英小文字・数字・ドット・"
        "アンダースコアで、英字で始めます。例：username {suggestion}",
        refused="そのユーザー名は使えません。{suggestion} はいかがですか。",
        change_limit="ユーザー名は{days}日間に{count}回変更しました。{day} からまた変更できます。",
    ),
}
