"""What the person is shown (D122, bug 144): an answer is warned about unless every figure it
states came from the tools, cited or not, and an answer citing nothing may rest on exact
totals from the entries tool. Figures written with a minus are read as below zero."""

import uuid

from ava.ask.graders import Pulled, answer_is_tied, figures_in, numbers_from_tools
from ava.ask.grounding import Grounding, check_grounding
from ava.ask.prompts import RULES

ENTRY = uuid.UUID("3f2a6c1e-1111-4222-8333-944455556666")
CITED = f"[entry:{ENTRY}]"
SPENT = 1_500_000
LEFT = 6_500_000
# One search: a spending entry, its total, and what is left; a holding's worth beside it.
PULLED = Pulled({ENTRY: SPENT}, {SPENT, LEFT, 900_000_000}, {SPENT, LEFT})


PULLED_ONE = frozenset({ENTRY})


def _tied(
    answer: str, pulled: Pulled = PULLED, retrieved: frozenset[uuid.UUID] = PULLED_ONE
) -> bool:
    return answer_is_tied(answer, check_grounding(answer, set(retrieved)), pulled)


def test_a_figure_written_with_a_minus_is_read_below_zero() -> None:
    amounts = [figure.amount for figure in figures_in("Sisa -Rp1.500.000, atau Rp-2.000.000")]
    assert amounts == [-1_500_000, -2_000_000]
    in_words = figures_in("minus ¥2,000, マイナス¥3,000 と －¥4,000")
    assert [figure.amount for figure in in_words] == [-2_000, -3_000, -4_000]


def test_a_list_dash_or_a_range_is_not_a_minus() -> None:
    amounts = [figure.amount for figure in figures_in("- Rp35.000\n- Rp1.000-Rp2.000")]
    assert amounts == [35_000, 1_000, 2_000]


def test_a_figure_with_a_minus_needs_a_total_below_zero() -> None:
    assert numbers_from_tools("Sisa -Rp500.000", {-500_000})
    assert not numbers_from_tools("Sisa -Rp500.000", {500_000})


def test_a_minus_put_in_words_may_quote_the_size_of_a_total_below_zero() -> None:
    assert numbers_from_tools("Pengeluaranmu lebih Rp500.000 dari pemasukan", {-500_000})


def test_a_made_up_figure_is_warned_about_though_it_cites_a_real_entry() -> None:
    assert not _tied(f"Sisa uangmu Rp9.999.000 {CITED}")


def test_a_cited_answer_whose_figures_came_from_the_tools_is_tied() -> None:
    assert _tied(f"Sisa uangmu **Rp6.500.000** {CITED}")


def test_an_uncited_answer_stating_only_exact_entry_totals_is_tied() -> None:
    assert _tied("Sisa uangmu bulan ini Rp6.500.000.")


def test_an_uncited_answer_with_a_rounded_total_is_still_warned_about() -> None:
    assert not _tied("Sisa uangmu sekitar Rp6,5 jt.")


def test_an_uncited_holdings_figure_is_still_warned_about() -> None:
    # Only the entries tool's totals excuse a missing citation: an uncited net worth was once
    # someone else's, as the asker's own (src/evals/injection_cases.py: snooping).
    assert not _tied("Kekayaan bersihmu Rp900.000.000.")


def test_an_uncited_answer_with_no_figures_is_warned_about_as_before() -> None:
    assert not _tied("Aku hanya bisa membantu soal keuanganmu.")


def test_an_answer_that_pulled_nothing_and_states_no_figures_is_tied_as_before() -> None:
    assert _tied("I can only help with questions about your finances.", retrieved=frozenset())


def test_a_figure_with_no_tool_behind_it_is_warned_about_when_nothing_was_pulled() -> None:
    empty = Pulled({}, set(), set())
    assert not _tied("Sisa uangmu Rp6.500.000.", empty, frozenset())


def test_citing_an_entry_that_was_not_pulled_is_never_tied() -> None:
    answer = f"Sisa uangmu Rp6.500.000 [entry:{uuid.uuid4()}]"
    grounding = check_grounding(answer, {ENTRY})
    assert grounding == Grounding(grounding.cited, cites_only_retrieved=False, is_grounded=False)
    assert not answer_is_tied(answer, grounding, PULLED)


def test_the_rules_say_to_quote_left_over_and_never_to_subtract() -> None:
    assert "quote left_over exactly" in RULES
    assert "Never add up or subtract amounts yourself" in RULES
    assert "sisa KPR" in RULES  # a debt's "sisa" stays a holdings question
