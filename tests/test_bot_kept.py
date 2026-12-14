"""The bot's kept lists stay bounded (bot/people.py: keep_newest): waiting messages, a
draft's own categories and kinds, and people's kinds as last fetched."""

from bot.people import keep_newest


def test_past_the_limit_the_oldest_is_dropped() -> None:
    kept: dict[str, int] = {}
    for number in range(4):
        keep_newest(kept, f"draft-{number}", number, limit=3)
    assert list(kept) == ["draft-1", "draft-2", "draft-3"]


def test_a_key_kept_again_holds_its_place_and_takes_the_new_value() -> None:
    kept = {"draft-0": 0, "draft-1": 1}
    keep_newest(kept, "draft-0", 10, limit=2)
    keep_newest(kept, "draft-2", 2, limit=2)
    assert kept == {"draft-1": 1, "draft-2": 2}
