"""Questions of someone whose time runs out (D160): is it still free, why is my account
frozen, when is it deleted. "Gratis" is still read, as people go on saying it."""

import pytest

from ava.parsing.plan_questions import PlanQuestion, PlanTopic, read_plan_message

FREE_MONTH = (
    "masih gratis?",
    "masih gratis ga",
    "kok statusnya masih gratis",
    "bulan gratis",
    "bulan gratisku sampai kapan",
    "gratis sampai kapan?",
    "is it still free?",
    "まだ無料ですか",
)
NO_FREE_PLAN = ("ada paket gratis ga", "masih ada paket gratis?", "is there a free plan?")
FROZEN = (
    "kenapa akunku dibekukan",
    "knp akunku dibekuin?",
    "kok akun saya dibekukan",
    "why is my account frozen",
    "なぜ凍結されましたか",
)
DELETED_WHEN = (
    "kapan dihapus",
    "kapan akunku dihapus?",
    "akunku bakal dihapus kapan",
    "dataku dihapus kapan",
    "when will my account be deleted?",
    "アカウントはいつ削除されますか",
)
ROWS = (
    [(text, PlanTopic.FREE_MONTH, ("trial",)) for text in FREE_MONTH]
    + [(text, PlanTopic.FREE_STUFF, ()) for text in NO_FREE_PLAN]
    + [(text, PlanTopic.PAUSED, ("paid_while_paused",)) for text in FROZEN]
    + [(text, PlanTopic.DELETE_ACCOUNT, ("unpaid_deletion",)) for text in DELETED_WHEN]
)


@pytest.mark.parametrize(("text", "topic", "details"), ROWS)
def test_a_question_about_running_out_is_read_as_one_question(
    text: str, topic: PlanTopic, details: tuple[str, ...]
) -> None:
    message = read_plan_message(text)
    assert message is not None
    assert message.questions == (PlanQuestion(topic, None, details),)


@pytest.mark.parametrize(
    "text",
    [
        "ongkir masih gratis",
        "kopi gratis",
        "masih gratis 20rb",
        "kapan dihapus catatan kopi",
        "hapus akun",  # the chats' own delete command
    ],
)
def test_other_things_free_or_deleted_are_not_the_plans(text: str) -> None:
    assert read_plan_message(text) is None
