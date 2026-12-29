"""The plan menu as a chat shows it (D147): numbered lines under the intro.

bot/plan_answers.py decides when the menu is the answer (a message that names the plan and
asks nothing the reader knows); this words it. The items, their order and their names come
from the answer texts' [menu] table (bot/plan_answer_texts/), never from code.
"""

from bot.plan_answers import PlanReply
from bot.plan_texts import MenuTexts


def menu_text(menu: MenuTexts) -> str:
    """The intro, one "1. Harga" line per item, then the outro."""
    numbered = [f"{number}. {item.label}" for number, item in enumerate(menu.items, start=1)]
    return "\n".join([menu.intro, *numbered, menu.outro])


def reply_texts(reply: PlanReply) -> list[str]:
    """The messages to send for `reply`: its lines, then the menu as one message."""
    if reply.menu is None:
        return reply.lines
    return [*reply.lines, menu_text(reply.menu)]
