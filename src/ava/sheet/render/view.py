"""What the two tabs are drawn from: one person's holdings, their worth today (D54), and the
sheet's own language and theme. Built by src/ava/sheet/update.py.
"""

from dataclasses import dataclass
from datetime import datetime

from ava.content.sheet_tables import SheetLanguage, SheetTheme
from ava.worth import Holding, Worth


@dataclass(frozen=True)
class SheetView:
    language: SheetLanguage  # the sheet's own, not Yosan's (design, section 2)
    theme: SheetTheme
    home: str  # the home currency's code (D39)
    time_zone: str  # the person's IANA zone, for "Diperbarui oleh Yosan" (D43)
    updated_at: datetime  # aware
    worth: Worth  # today in the person's zone: the lines that count, and the totals
    holdings: list[Holding]  # every holding, closed ones included (AS8)
    summary_tab_id: int
    holdings_tab_id: int
