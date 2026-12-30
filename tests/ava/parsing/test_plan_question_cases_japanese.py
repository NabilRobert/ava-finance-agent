"""Plan questions in Japanese (D147): at least one sentence for every topic, read with the
case it names, so no topic is reachable in Indonesian and English only. Every sentence is
made up."""

import pytest

from ava.parsing.plan_questions import PlanQuestion, PlanTopic, read_plan_question

T = PlanTopic

JAPANESE: list[tuple[str, PlanTopic, tuple[str, ...]]] = [
    ("Pribadiとは何ですか", T.ABOUT, ()),
    ("何が無料？", T.FREE_STUFF, ()),
    ("無料でできる？", T.FREE_STUFF, ()),
    ("Pribadiの料金はいくら？", T.PRICE, ()),
    ("料金を教えて", T.PRICE, ()),
    ("学割はある？", T.PROMO, ("code",)),
    ("無料体験はありますか", T.FREE_MONTH, ("trial",)),
    ("お試し期間はある？", T.FREE_MONTH, ("trial",)),
    ("Pribadiに申し込みたい", T.SIGN_UP, ()),
    ("申し込み方法を教えて", T.SIGN_UP, ("steps",)),
    ("プランを更新したい", T.RENEW, ()),
    ("更新の方法は？", T.RENEW, ()),
    ("私のプランはいつまで？", T.STATUS, ()),
    ("Pribadiの上限は？", T.LIMITS, ()),
    ("プランが終わったらどうなる？", T.PLAN_END, ()),
    ("更新しないとデータは消える？", T.PLAN_END, ("what_happens",)),
    ("プランはいつから始まる？", T.START_DAY, ("when",)),
    ("いつから使える？", T.START_DAY, ("when",)),
    ("支払い方法を教えて", T.HOW_TO_PAY, ()),
    ("どうやって払うの？", T.HOW_TO_PAY, ()),
    ("ここに振り込んで大丈夫？", T.SAFETY, ("real_account",)),
    ("詐欺じゃないですか", T.SAFETY, ()),
    ("振込明細はどこに送る？", T.PROOF, ("how_to_send",)),
    ("スクショはどこに送れば？", T.PROOF, ("how_to_send",)),
    ("支払いの確認はいつ？", T.PAYMENT_CHECK, ()),
    ("なぜ拒否されたの？", T.REJECTED, ()),
    ("金額を間違えた", T.PAYMENT_PROBLEM, ("wrong_amount",)),
    ("多く振り込んだ", T.PAYMENT_PROBLEM, ("wrong_amount",)),
    ("返金できますか", T.MONEY_BACK, ()),
    ("返金してほしい", T.MONEY_BACK, ()),
    ("プランコードはどこ？", T.CODE, ()),
    ("プランをやめたい", T.STOP, ()),
    ("解約したい", T.STOP, ()),
    ("Pribadiは二人で使える？", T.SHARING, ("how_many",)),
    ("家族で使える？", T.SHARING, ("how_many",)),
    ("領収書がほしい", T.RECEIPT, ("invoice",)),
    ("領収書を発行できますか", T.RECEIPT, ("invoice",)),
    ("Usahaプランとは？", T.BUSINESS, ()),
    ("事業用のプランはある？", T.BUSINESS, ("covered",)),
    ("同じアカウント？", T.ONE_ACCOUNT, ()),
    ("払ったのに無料", T.ONE_ACCOUNT, ("paid_not_active",)),
    ("ページが開かない", T.WEB_ACCESS, ("find_page",)),
    ("プランのページはどこ？", T.WEB_ACCESS, ()),
    ("アカウントを削除したらプランは？", T.DELETE_ACCOUNT, ("with_plan",)),
    ("アカウントが凍結", T.PAUSED, ("paid_while_paused",)),
    ("通知を止めたい", T.REMINDERS, ("off",)),
    ("Yosanが止まっていた", T.DOWNTIME, ("was_down",)),
    ("担当者と話したい", T.TALK_TO_US, ("admin",)),
]


@pytest.mark.parametrize(("text", "topic", "details"), JAPANESE)
def test_a_japanese_plan_question_is_read_with_its_case(
    text: str, topic: PlanTopic, details: tuple[str, ...]
) -> None:
    assert read_plan_question(text) == PlanQuestion(topic, None, details)


def test_every_topic_has_a_japanese_sentence() -> None:
    assert {topic for _, topic, _ in JAPANESE} == set(PlanTopic)
