"""The sheet's colour pairings meet WCAG AA in every theme (design, section 2), as
web/tests/contrast.test.ts checks the web's: 4.5:1 for every text the sheet draws, since
its largest text over a colour is 12 pt, under WCAG's large size."""

import pytest

from ava.content.sheet_tables import SheetTheme
from ava.sheet.render.palette import palette_for

BODY = 4.5
WHITE = "FFFFFF"  # Google's own cell colour, behind the Ringkasan's labels and footer
LINEAR_UNDER = 0.03928  # WCAG 2's sRGB to linear light
CHANNELS = (0.2126, 0.7152, 0.0722)

# (text, background): each pairing the renderer draws.
PAIRINGS = [
    ("ink", "page"),  # the title rows
    ("muted", "page"),
    ("on_brand", "brand"),  # the header band, ASET
    ("ink", "card"),  # the rows and their stripes
    ("ink", "sunk"),
    ("ink", "on_brand_muted"),  # the Nilai column, the sub-bands
    ("muted", "card"),  # a closed holding
    ("muted", "sunk"),
    ("muted", "on_brand_muted"),
    ("link", "card"),  # the owed side
    ("link", "sunk"),
    ("on_accent", "accent"),  # UTANG
    ("on_brand", "ledge"),  # net worth
    ("on_brand_muted", "ledge"),
    ("ink", WHITE),  # the Ringkasan's labels, Indikator, the footer
    ("muted", WHITE),
    ("link", WHITE),
    ("brand", WHITE),
]


def _luminance(hex_colour: str) -> float:
    linear: list[float] = []
    for start in (0, 2, 4):
        channel = int(hex_colour[start : start + 2], 16) / 255
        is_dark = channel <= LINEAR_UNDER
        linear.append(channel / 12.92 if is_dark else ((channel + 0.055) / 1.055) ** 2.4)
    return sum(weight * value for weight, value in zip(CHANNELS, linear, strict=True))


def _contrast(one: str, other: str) -> float:
    lighter, darker = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


@pytest.mark.parametrize("theme", list(SheetTheme))
def test_every_text_pairing_meets_wcag_aa(theme: SheetTheme) -> None:
    tokens = vars(palette_for(theme)) | {WHITE: WHITE}
    failures = [
        f"{text} on {background}: {_contrast(tokens[text], tokens[background]):.2f}"
        for text, background in PAIRINGS
        if _contrast(tokens[text], tokens[background]) < BODY
    ]
    assert failures == []
