"""The points about paying that agreement v11's summaries share (D160): Telegram's
(bot/agreement.py) and WhatsApp's (whatsapp/sign_up_lines.py). The agreement itself says it
in full, under "Paket berbayar" and "Berapa lama" (src/ava/agreement/texts/v11.*.md)."""

from typing import Final

from bot.language import Language

# The first month is free, an unpaid account is frozen and then deleted, and who is exempt.
UNPAID_POINT: Final[dict[Language, str]] = {
    "id": (
        "• Yosan berbayar, dan bulan pertama gratis. Akun yang belum dibayar dibekukan, lalu "
        "dihapus bersama semua datanya setelah 30 hari. Anda diingatkan sebelumnya. Akun yang "
        "sudah ada sebelum versi 11 berlaku tidak perlu membayar.\n"
    ),
    "en": (
        "• Yosan is a paid service, and the first month is free. An unpaid account is frozen, "
        "then deleted with all its data after 30 days. You're reminded first. An account that "
        "existed before version 11 took effect doesn't have to pay.\n"
    ),
    "ja": (
        "• Yosan は有料で、最初の1か月は無料です。お支払いのないアカウントは凍結され、30日後に"
        "すべてのデータとともに削除されます。その前にお知らせします。バージョン11が有効になる"
        "前からあるアカウントは、支払う必要がありません。\n"
    ),
}
# What stays after an account is deleted, so the free month can't be taken twice.
FINGERPRINT_POINT: Final[dict[Language, str]] = {
    "id": (
        "• Setelah akun dihapus, Yosan menyimpan sidik jari terkunci dari ID, nomor telepon, "
        "dan email Anda, agar bulan gratis hanya bisa dipakai sekali.\n"
    ),
    "en": (
        "• After an account is deleted, Yosan keeps a keyed fingerprint of your ids, phone "
        "number and email, so the free month can only be used once.\n"
    ),
    "ja": (
        "• アカウントが削除されたあと、無料の1か月を一度しか使えないようにするため、ID、"
        "電話番号、メールアドレスの鍵付き指紋を保管します。\n"
    ),
}
