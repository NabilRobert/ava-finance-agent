"""The connect walkthrough's words on Telegram (A6a), in English, Indonesian and Japanese.

The same words as the web's walkthrough (web/src/i18n/*/sheet.ts, `sheet.walk`), so a person
switching between the two reads the same steps; only step 4's last line differs, since in a
chat the link is sent rather than checked with a button. Google's own button names are
marked **like this** and sent bold (bot/sheet_walk.py). The refusals are keyed by Yosan's
problem names (src/ava/sheet/connect.py, `ConnectProblem`).
"""

from dataclasses import dataclass

from aiogram.types import User

from bot.language import language_of


@dataclass(frozen=True)
class WalkPage:
    title: str
    lines: tuple[str, ...]
    app: str = ""  # how the Google Sheets phone app does it, when it differs


@dataclass(frozen=True)
class WalkLines:
    intro_title: str
    intro_text: str
    computer: str
    plan: str
    plan_items: tuple[str, ...]
    start_button: str
    step_of: str  # {n} {total}
    done_button: str
    recheck_button: str
    new_sheet_button: str
    expires_in: str  # {n}
    pages: dict[str, WalkPage]  # new, share, code, link
    refused: dict[str, str]


EN = WalkLines(
    intro_title="Connect a Google Sheet",
    intro_text=(
        "We'll do it together, one step at a time. It takes about 3 minutes and a Google account."
    ),
    computer="🖥 It's easier on a computer, but a phone works too.",
    plan="What you'll do:",
    plan_items=("Make an empty sheet", "Share it with Yosan", "Type one code", "Send its link"),
    start_button="Start →",
    step_of="Step {n} of {total}",
    done_button="✅ Done",
    recheck_button="🔁 Done, check again",
    new_sheet_button="Open a new sheet ↗",
    expires_in="lasts {n} more minutes",
    pages={
        "new": WalkPage(
            "Make an empty sheet",
            (
                "Tap **Open a new sheet** below. Google opens an empty sheet in a new tab.",
                "If asked, sign in with your Google account.",
                "Leave that tab open, then come back here.",
            ),
        ),
        "share": WalkPage(
            "Share it with Yosan",
            (
                "In the new sheet, tap the **Share** button at the top right.",
                "Paste Yosan's address in the **Add people** box:",
                "Make sure it says **Editor** next to it. If it says **Viewer**, tap it and "
                "pick **Editor**.",
                "Tap **Send**. If Google asks anything else, choose to share anyway.",
            ),
            app="📱 In the Google Sheets app: tap ⋮ › Share & export › Share.",
        ),
        "code": WalkPage(
            "Type the code in box A1",
            (
                "Go back to the sheet. Tap the top-left box: that is **A1**.",
                "Type this code, then press **Enter**:",
                "Capital or small letters, it doesn't matter.",
            ),
        ),
        "link": WalkPage(
            "Send Yosan the sheet's link",
            (
                "In the sheet, tap **Share** again, then **Copy link**.",
                "Or copy the address from the browser's address bar: it starts with "
                "docs.google.com.",
                "Paste it in this chat and send it.",
            ),
            app="📱 In the app: tap ⋮ › Share & export › Copy link.",
        ),
    },
    refused={
        "cant_open": (
            "Yosan can't open that sheet yet. Check this step: Share, Yosan's address, then Send."
        ),
        "viewer_only": "The sheet is shared as Viewer. Change it to Editor (line 3 below).",
        "wrong_code": "Box A1 says something else. Type this code in A1 of the first tab.",
        "code_expired": "The code has expired. Type this new one in A1.",
        "not_empty": (
            "That sheet already has things in it. Make a new empty one, then go through the "
            "steps again."
        ),
        "not_a_sheets_link": "That isn't a Google Sheets link. Copy the link again (see below).",
        "google_busy": "Google didn't answer. Try again in a minute.",
        "too_many_tries": "Too many tries. Wait a little and try again.",
    },
)

ID = WalkLines(
    intro_title="Sambungkan Google Sheet",
    intro_text=(
        "Kita lakukan bersama, langkah demi langkah. Butuh sekitar 3 menit dan akun Google."
    ),
    computer="🖥 Lebih mudah di komputer, tapi bisa juga di HP.",
    plan="Yang akan kamu lakukan:",
    plan_items=("Buat sheet kosong", "Bagikan ke Yosan", "Ketik satu kode", "Kirim link-nya"),
    start_button="Mulai →",
    step_of="Langkah {n} dari {total}",
    done_button="✅ Sudah",
    recheck_button="🔁 Sudah, periksa lagi",
    new_sheet_button="Buka sheet baru ↗",
    expires_in="berlaku {n} menit lagi",
    pages={
        "new": WalkPage(
            "Buat sheet kosong",
            (
                "Ketuk **Buka sheet baru** di bawah. Google membuka sheet kosong di tab baru.",
                "Kalau diminta, masuk dengan akun Google kamu.",
                "Biarkan tab itu terbuka, lalu kembali ke sini.",
            ),
        ),
        "share": WalkPage(
            "Bagikan ke Yosan",
            (
                "Di sheet baru, ketuk tombol **Bagikan (Share)** di kanan atas.",
                "Tempel alamat Yosan ini di kotak **Tambahkan orang (Add people)**:",
                "Pastikan di sebelahnya tertulis **Editor**. Kalau tertulis **Pelihat "
                "(Viewer)**, ketuk lalu pilih **Editor**.",
                "Ketuk **Kirim (Send)**. Kalau Google menanyakan sesuatu lagi, pilih untuk "
                "tetap membagikan.",
            ),
            app="📱 Di aplikasi Google Sheets: ketuk ⋮ › Bagikan & ekspor › Bagikan.",
        ),
        "code": WalkPage(
            "Ketik kode di kotak A1",
            (
                "Kembali ke sheet. Ketuk kotak paling kiri atas: itu **A1**.",
                "Ketik kode ini, lalu tekan **Enter**:",
                "Huruf besar atau kecil sama saja.",
            ),
        ),
        "link": WalkPage(
            "Kirim link sheet ke Yosan",
            (
                "Di sheet, ketuk **Bagikan (Share)** lagi, lalu **Salin link (Copy link)**.",
                "Atau salin alamat dari bilah alamat browser: dimulai dengan docs.google.com.",
                "Tempel di chat ini, lalu kirim.",
            ),
            app="📱 Di aplikasi: ketuk ⋮ › Bagikan & ekspor › Salin link.",
        ),
    },
    refused={
        "cant_open": (
            "Yosan belum bisa membuka sheet itu. Cek langkah ini: Bagikan, alamat Yosan, lalu "
            "Kirim."
        ),
        "viewer_only": (
            "Sheet dibagikan sebagai Pelihat (Viewer). Ubah ke Editor (langkah 3 di bawah)."
        ),
        "wrong_code": "Kotak A1 berisi hal lain. Ketik kode ini di A1 tab pertama.",
        "code_expired": "Kodenya sudah kedaluwarsa. Ketik kode baru ini di A1.",
        "not_empty": (
            "Sheet itu sudah berisi sesuatu. Buat sheet baru yang kosong, lalu ulangi langkahnya."
        ),
        "not_a_sheets_link": "Itu bukan link Google Sheets. Salin link-nya lagi (lihat di bawah).",
        "google_busy": "Google tidak menjawab. Coba lagi sebentar lagi.",
        "too_many_tries": "Terlalu banyak percobaan. Tunggu sebentar lalu coba lagi.",
    },
)

JA = WalkLines(
    intro_title="Googleスプレッドシートをつなぐ",
    intro_text="一緒に1ステップずつ進めます。3分ほどかかり、Googleアカウントが必要です。",
    computer="🖥 パソコンのほうが簡単ですが、スマホでもできます。",
    plan="やること:",
    plan_items=(
        "空のシートを作る",
        "Yosanに共有する",
        "コードを1つ入力する",
        "リンクを送る",
    ),
    start_button="はじめる →",
    step_of="ステップ {n}/{total}",
    done_button="✅ できた",
    recheck_button="🔁 できた、もう一度確認",
    new_sheet_button="新しいシートを開く ↗",
    expires_in="あと{n}分有効",
    pages={
        "new": WalkPage(
            "空のシートを作る",
            (
                "下の**新しいシートを開く**をタップします。"
                "Googleが新しいタブで空のシートを開きます。",
                "求められたら、Googleアカウントでログインしてください。",
                "そのタブは開いたままにして、ここに戻ってきてください。",
            ),
        ),
        "share": WalkPage(
            "Yosanに共有する",
            (
                "新しいシートで、右上の**共有 (Share)** ボタンをタップします。",
                "**ユーザーやグループを追加 (Add people)** の欄に、"
                "このYosanのアドレスを貼り付けます:",
                "横に**編集者 (Editor)** と表示されているか確認します。"
                "**閲覧者 (Viewer)** なら、タップして**編集者**を選びます。",
                "**送信 (Send)** をタップします。"
                "Googleがほかに何か聞いてきたら、共有を続けるほうを選んでください。",
            ),
            app="📱 Googleスプレッドシートのアプリでは: ⋮ › 共有とエクスポート › 共有 をタップ。",
        ),
        "code": WalkPage(
            "セルA1にコードを入力する",
            (
                "シートに戻ります。いちばん左上のマスをタップします。そこが**A1**です。",
                "このコードを入力して、**Enter** を押します:",
                "大文字でも小文字でもかまいません。",
            ),
        ),
        "link": WalkPage(
            "シートのリンクをYosanに送る",
            (
                "シートで**共有 (Share)** をもう一度タップし、"
                "**リンクをコピー (Copy link)** を選びます。",
                "または、ブラウザのアドレスバーからアドレスをコピーします。"
                "docs.google.com で始まります。",
                "このチャットに貼り付けて送信してください。",
            ),
            app="📱 アプリでは: ⋮ › 共有とエクスポート › リンクをコピー をタップ。",
        ),
    },
    refused={
        "cant_open": (
            "Yosanはまだそのシートを開けません。"
            "このステップを確認してください: 共有、Yosanのアドレス、送信。"
        ),
        "viewer_only": (
            "シートが閲覧者 (Viewer) として共有されています。"
            "編集者 (Editor) に変えてください (下の3)。"
        ),
        "wrong_code": ("セルA1の内容が違います。最初のタブのA1にこのコードを入力してください。"),
        "code_expired": "コードの期限が切れました。この新しいコードをA1に入力してください。",
        "not_empty": (
            "そのシートにはすでに内容があります。"
            "新しい空のシートを作って、もう一度ステップを進めてください。"
        ),
        "not_a_sheets_link": (
            "Googleスプレッドシートのリンクではありません。"
            "もう一度リンクをコピーしてください (下を参照)。"
        ),
        "google_busy": "Googleから応答がありません。少ししてからもう一度試してください。",
        "too_many_tries": "試行回数が多すぎます。少し待ってからもう一度試してください。",
    },
)

WALK_LINES = {"en": EN, "id": ID, "ja": JA}


def walk_lines_for(user: User | None) -> WalkLines:
    return WALK_LINES[language_of(user)]
