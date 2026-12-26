"""What WhatsApp says when the settings word changes the setup's answers later (D113,
settings_change.py), in Indonesian, English and Japanese.

The questions are the first setup's (first_setup.py), with the value each one has now, a way
to keep it and a way out. The currency question carries the web's Account note on the same
change (web/src/i18n/*/pages.ts: homeCurrencyNote), so both say only new entries follow it.
The choices' labels and the "not a choice" lines come from the first setup's own sources.
One record per language, every field filled.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language


@dataclass(frozen=True)
class SettingsLines:
    language_question: str  # {step} {count} {current}; the languages follow
    currency_question: str  # {step} {count} {current}; the currencies follow
    zone_question: str  # {step} {count} {current}; the zones follow
    no_zone: str  # {current} for a zone the setup doesn't offer
    reply_hint: str  # {skip} {cancel}: under each numbered list
    saved: str  # {language} {currency} {zone}: the values now, after a change
    unchanged: str  # every question kept as it was
    cancelled: str  # "batal", or an entry that closed the questions: nothing was changed
    not_saved: str  # {settings}: Ava refused or was down, so nothing was changed


ID: Final = SettingsLines(
    language_question="⚙️ Pengaturan {step}/{count}: bahasa. Sekarang: {current}.",
    currency_question=(
        "⚙️ Pengaturan {step}/{count}: mata uang utama. Sekarang: {current}. Jumlah tanpa "
        "tanda dibaca dalam mata uang ini. Mengubahnya hanya mengubah catatan baru: catatan "
        "lama tetap dalam mata uangnya, tidak ada yang dikonversi, dan totalmu menampilkan "
        "rupiah dan yen terpisah."
    ),
    zone_question=(
        '⚙️ Pengaturan {step}/{count}: zona waktu, untuk tanggal catatan dan "kemarin". '
        "Sekarang: {current}."
    ),
    no_zone="zona lain",
    reply_hint=(
        "Balas dengan nomornya, *{skip}* agar tetap, atau *{cancel}* untuk keluar tanpa "
        "mengubah apa pun."
    ),
    saved="✅ Disimpan: {language}, {currency}, {zone}.",
    unchanged="Oke, tidak ada yang diubah.",
    cancelled="Pengaturan ditutup, tidak ada yang diubah.",
    not_saved=(
        "Pengaturan belum tersimpan karena ada gangguan, jadi tidak ada yang diubah. Coba "
        "lagi nanti dengan *{settings}*."
    ),
)

EN: Final = SettingsLines(
    language_question="⚙️ Settings {step}/{count}: language. Now: {current}.",
    currency_question=(
        "⚙️ Settings {step}/{count}: home currency. Now: {current}. Plain amounts are read in "
        "it. Changing it changes new entries only: past entries keep their currency, nothing "
        "is converted, and your totals show rupiah and yen separately."
    ),
    zone_question=(
        '⚙️ Settings {step}/{count}: time zone, for entry dates and "yesterday". Now: {current}.'
    ),
    no_zone="another zone",
    reply_hint="Reply with its number, *{skip}* to keep it, or *{cancel}* to leave unchanged.",
    saved="✅ Saved: {language}, {currency}, {zone}.",
    unchanged="OK, nothing changed.",
    cancelled="Settings closed, nothing changed.",
    not_saved=(
        "Your settings weren't saved because something went wrong, so nothing changed. Try "
        "again later with *{settings}*."
    ),
)

JA: Final = SettingsLines(
    language_question="⚙️ 設定 {step}/{count}：言語。現在：{current}。",
    currency_question=(
        "⚙️ 設定 {step}/{count}：基本の通貨。現在：{current}。記号なしの金額はこの通貨で読みます。"
        "変更しても新しい記録だけが変わります。これまでの記録は元の通貨のまま、換算はせず、"
        "合計はルピアと円で別々に表示します。"
    ),
    zone_question=(
        "⚙️ 設定 {step}/{count}：タイムゾーン（記録の日付と「昨日」に使います）。現在：{current}。"
    ),
    no_zone="その他のゾーン",
    reply_hint="番号で返信してください。変えないなら *{skip}*、何も変えずにやめるなら *{cancel}*。",
    saved="✅ 保存しました：{language}、{currency}、{zone}。",
    unchanged="わかりました。何も変更していません。",
    cancelled="設定を閉じました。何も変更していません。",
    not_saved=(
        "問題が起きたため保存できず、何も変更していません。"
        "あとで *{settings}* でもう一度お試しください。"
    ),
)

SETTINGS_LINES: Final[dict[Language, SettingsLines]] = {"id": ID, "en": EN, "ja": JA}
