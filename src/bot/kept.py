"""Bounded memory for the chats: what the bot keeps between messages never grows past a limit,
since a restart is the only other thing that clears it. Its own module, so what bot/people.py
imports can keep through it too; bot/people.py re-exports it for the rest."""


def keep_newest[Value](kept: dict[str, Value], key: str, value: Value, limit: int) -> None:
    """Keeps `value` under `key`, then drops the oldest past `limit`: the bot's kept lists
    (waiting messages, a draft's own categories and kinds, people's kinds) stay bounded.
    A key kept again holds its place, so "oldest" is the first kept."""
    kept[key] = value
    while len(kept) > limit:
        kept.pop(next(iter(kept)))
