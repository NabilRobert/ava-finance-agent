"""The username word (src/ava/parsing/username_words.py, D144): only "username" sets one, in
any case, as a Telegram command too, so no other message is taken as the answer."""

import pytest

from ava.parsing.username_words import read_username_word


@pytest.mark.parametrize(
    ("text", "typed"),
    [
        ("username citra", "citra"),
        ("Username  Citra2 ", "Citra2"),
        ("username: citra", "citra"),
        ("/username citra", "citra"),
        ("/username@yosan_bot citra", "citra"),
    ],
)
def test_the_word_with_a_name_gives_the_name(text: str, typed: str) -> None:
    assert read_username_word(text) == typed


@pytest.mark.parametrize("text", ["username", "USERNAME", "/username", "username:"])
def test_the_word_alone_asks_what_theirs_is(text: str) -> None:
    assert read_username_word(text) == ""


@pytest.mark.parametrize(
    "text", ["kopi 25rb", "usernames", "usernamecitra", "ganti username citra", "bantuan"]
)
def test_any_other_message_is_not_the_word(text: str) -> None:
    assert read_username_word(text) is None


def test_a_line_break_typed_in_the_name_reaches_ava_to_be_refused() -> None:
    assert read_username_word("username citra\nwulan") == "citra\nwulan"
