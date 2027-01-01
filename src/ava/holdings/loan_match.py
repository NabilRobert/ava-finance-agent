"""Which of a person's loans a spending entry pays (D162), by what both names are about."""

from collections.abc import Sequence

from ava.holdings.worth import Holding
from ava.parsing.loan_subjects import loan_subject, paid_subject


def loans_paid_by(entry_name: str, loans: Sequence[Holding]) -> list[Holding]:
    """Every loan the name could mean; none when the entry pays no loan.

    The same subject wins. Otherwise one may say more than the other ("cicilan motor" for
    "Motor Beat", and the other way round). A payment that names nothing could be any."""
    paid = paid_subject(entry_name)
    if paid is None:
        return []
    subjects = [(loan, loan_subject(loan.name)) for loan in loans]
    same = [loan for loan, subject in subjects if subject == paid]
    if same:
        return same
    if not paid:
        return list(loans)
    return [loan for loan, subject in subjects if subject and (subject <= paid or paid <= subject)]
