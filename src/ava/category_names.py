"""How a category a person makes is named (D60), shared by Yosan and the bot: each word
capitalised, the rest lower case, single spaces, so "kopi  SUSU" and "Kopi Susu" are one."""


def tidy_name(typed: str) -> str:
    """ "kopi  SUSU" -> "Kopi Susu"."""
    return " ".join(word[:1].upper() + word[1:].lower() for word in typed.split())
