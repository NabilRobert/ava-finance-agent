"""The words of the sign-in code email, in the page's three languages (D74, D86).

Plain text only: no HTML to render or to look like a phishing template, no link to click
(the code is typed on the page that asked for it), and the code in the subject so it shows
in a phone's notification. The last line says what to do with an email nobody asked for.
"""

from ava.signin.email_sender import CodeEmail

DEFAULT_LANGUAGE = "id"  # Yosan's first language, if a code is ever asked for in another

CODE_EMAILS = {
    "id": (
        "Kode masuk Yosan: {code}",
        "Kode masuk Yosan-mu: {code}\n\n"
        "Kode ini berlaku {minutes} menit dan hanya bisa dipakai sekali. Ketik di halaman "
        "yang memintanya.\n\n"
        "Tidak merasa meminta kode? Abaikan saja email ini.\n\nYosan",
    ),
    "en": (
        "Your Yosan sign-in code: {code}",
        "Your Yosan sign-in code is {code}.\n\n"
        "It works for {minutes} minutes, once. Type it on the page that asked for it.\n\n"
        "Didn't ask for a code? You can ignore this email.\n\nYosan",
    ),
    "ja": (
        "Yosan のサインインコード: {code}",
        "Yosan のサインインコードは {code} です。\n\n"
        "{minutes} 分間、1 回だけ使えます。コードを求めたページに入力してください。\n\n"
        "心当たりがない場合は、このメールは無視してください。\n\nYosan",
    ),
}


def code_email_text(email: CodeEmail) -> tuple[str, str]:
    """The subject and the plain-text body for `email`, in its language."""
    subject, body = CODE_EMAILS.get(email.language, CODE_EMAILS[DEFAULT_LANGUAGE])
    return subject.format(code=email.code), body.format(code=email.code, minutes=email.minutes)
