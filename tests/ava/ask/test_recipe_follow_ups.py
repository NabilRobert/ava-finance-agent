"""Follow-ups code answers (D155): the last question's recipe with one part changed, rebuilt
from the question the chat remembers, through /v1/questions on the web chat. The person has
two coffees this month, one last month, and petrol last month only (recipe_people.py)."""

from ...conftest import Databases
from ...support.recipe_people import ask, person


async def test_a_follow_up_naming_a_period_asks_the_last_question_for_it(
    databases: Databases,
) -> None:
    user_id, _ = await person(databases)

    await ask(databases, user_id, "berapa kopi bulan ini", channel="web")
    answered = await ask(databases, user_id, "kalo bulan lalu?", channel="web")

    assert answered.model_calls == []
    assert 'pengeluaran untuk "kopi": Rp12.000, dari 1 catatan.' in answered.text


async def test_a_follow_up_in_english_keeps_the_name_and_changes_the_period(
    databases: Databases,
) -> None:
    user_id, _ = await person(databases)

    await ask(databases, user_id, "how much on coffee this month", channel="web")
    answered = await ask(databases, user_id, "and last month?", channel="web")

    assert answered.model_calls == []
    assert 'spending on "coffee": Rp12.000, from 1 entry.' in answered.text


async def test_a_follow_up_asking_the_biggest_keeps_the_name_and_period(
    databases: Databases,
) -> None:
    user_id, _ = await person(databases)

    await ask(databases, user_id, "berapa kopi bulan ini", channel="web")
    answered = await ask(databases, user_id, "yg paling besar?", channel="web")

    assert answered.model_calls == []
    assert 'pengeluaran untuk "kopi" yang terbesar:' in answered.text
    assert "Kopi Kenangan" in answered.text and "Kopi susu" not in answered.text


async def test_follow_ups_chain_each_on_the_one_before(databases: Databases) -> None:
    user_id, _ = await person(databases)

    await ask(databases, user_id, "berapa kopi bulan ini", channel="web")
    await ask(databases, user_id, "kalo bulan lalu", channel="web")
    answered = await ask(databases, user_id, "kalo bensin?", channel="web")

    assert answered.model_calls == []
    assert 'pengeluaran untuk "bensin": Rp50.000, dari 1 catatan.' in answered.text


async def test_a_follow_up_to_a_question_code_did_not_read_goes_to_the_ai(
    databases: Databases,
) -> None:
    user_id, _ = await person(databases)

    await ask(databases, user_id, "kenapa kopi mahal banget", channel="web")
    answered = await ask(databases, user_id, "kalo bulan lalu?", channel="web")

    assert answered.model_calls != []


async def test_a_follow_up_with_a_word_no_recipe_does_goes_to_the_ai(
    databases: Databases,
) -> None:
    user_id, _ = await person(databases)

    await ask(databases, user_id, "berapa kopi bulan ini", channel="web")
    answered = await ask(databases, user_id, "kalo tanpa kopi susu?", channel="web")

    assert answered.model_calls != []


async def test_a_follow_up_naming_no_subject_keeps_the_last_turn_s_name(
    databases: Databases,
) -> None:
    user_id, _ = await person(databases)

    await ask(databases, user_id, "bensin bulan lalu brp", channel="web")
    answered = await ask(databases, user_id, "yg terakhir kapan?", channel="web")

    assert "Bensin pertalite" in answered.text
    assert "Kopi" not in answered.text
