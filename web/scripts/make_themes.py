"""Writes web/src/theme-{mot,dun,ddo,ff4}.css from one table (the redesign hand-over, section 3).

Every theme sets the same tokens in light and dark; tests/contrast.test.ts checks each text
pairing meets WCAG AA. Run: python3 web/scripts/make_themes.py web/src, then npx prettier
--write on the files it writes.

It also writes the Google Sheet's colours (A6, design section 2) to
src/ava/sheet/render/sheet_colours.json, so the sheet reads this same table and never a copy;
tests/ava/sheet/test_sheet_render_colours.py checks the sheet's own pairings."""

import json
import random
import re
import sys
from pathlib import Path
from urllib.parse import quote

OUT = Path(sys.argv[1])
sys.path.insert(0, str(Path(__file__).parent))
import ddo_mask  # noqa: E402 -- the script's own folder, put on the path just above


def mask_shapes():
    """DDO's mask path with this file's {c} and {o} placeholders, each number to two places."""
    shapes = ddo_mask.tile_shapes().replace("{colour}", "{c}").replace("{opacity}", "{o}")
    return re.sub(
        r"-?\d+\.\d{3,}", lambda m: f"{float(m.group(0)):.2f}".rstrip("0").rstrip("."), shapes
    )


TILES = {
    "mot": (
        14,
        14,
        "<g fill='{c}' fill-opacity='{o}'><circle cx='3.5' cy='3.5' r='1.3'/><circle cx='10.5' cy='10.5' r='1.3'/></g>",
    ),
    "dun": (
        40,
        14,
        "<path d='M0 9 Q10 3 20 9 T40 9' fill='none' stroke='{c}' stroke-opacity='{o}' stroke-width='1.2'/>",
    ),
    # Doom's hooded mask, in a 60 x 66 half-drop tile (ddo_mask.py, from the DDO boards).
    "ddo": (ddo_mask.TILE_W, ddo_mask.TILE_H, mask_shapes()),
    "ff4": (
        48,
        48,
        "<g fill='{c}' fill-opacity='{o}'><path d='M12 5Q13 11 19 12Q13 13 12 19Q11 13 5 12Q11 11 12 5Z'/>"
        "<circle cx='36' cy='35' r='1.6'/><circle cx='34' cy='14' r='.9'/><circle cx='15' cy='38' r='.9'/></g>",
    ),
}


def tile(theme, colour, opacity):
    w, h, shapes = TILES[theme]
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}'>"
        + shapes.format(c=colour, o=opacity)
        + "</svg>"
    )
    return (
        'url("data:image/svg+xml,'
        + quote(svg, safe="=:/.,-' ").replace("'", "%27").replace(" ", "%20")
        + '")'
    )


# FF4's stars sparkle at random (hand-over section 6; yosan-redesign-scripts/sparkle.py, seed 4):
# a 288px tile of 6x6 cells of the 48px tile, each star with its own fixed-random duration
# (6-12s) and negative delay. At rest a star matches the still tile (opacity x 0.4 of its peak);
# a sparkle brightens and grows. Used only when motion is allowed (style.css, pattern.css).

SPARKLE_CELL, SPARKLE_CELLS, SPARKLE_SEED, REST_SHARE = 48, 6, 4, 0.4
STAR = "M{x} {y0}Q{x1} {y1} {x2} {y}Q{x1} {y3} {x} {y4}Q{xm} {y3} {x5} {y}Q{xm} {y1} {x} {y0}Z"
DOTS = ((36, 35, 1.6), (34, 14, 0.9), (15, 38, 0.9))
TWINKLE = (
    "@keyframes tw{0%,72%,100%{opacity:" + str(REST_SHARE) + ";transform:scale(.85)}"
    "82%{opacity:1;transform:scale(1.3)}90%{opacity:.7;transform:scale(1)}}"
    ".s{animation:tw 3s ease-in-out infinite;transform-box:fill-box;transform-origin:center}"
)


def sparkle_tile(colour, opacity):
    rng = random.Random(SPARKLE_SEED)
    size = SPARKLE_CELL * SPARKLE_CELLS
    peak = min(1.0, float(opacity) / REST_SHARE)
    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{size}' height='{size}' viewBox='0 0 {size} {size}'>",
        f"<style>{TWINKLE}</style><g fill='{colour}'>",
    ]
    for row in range(SPARKLE_CELLS):
        for col in range(SPARKLE_CELLS):
            left, top = col * SPARKLE_CELL, row * SPARKLE_CELL
            duration = round(rng.uniform(6, 12), 2)
            delay = round(rng.uniform(-12, 0), 2)
            cx, cy = left + 12, top + 12
            d = STAR.format(
                x=cx,
                y0=cy - 7,
                x1=cx + 1,
                y1=cy - 1,
                x2=cx + 7,
                y=cy,
                y3=cy + 1,
                y4=cy + 7,
                xm=cx - 1,
                x5=cx - 7,
            )
            parts.append(
                f"<path class='s' fill-opacity='{peak:.2f}' style='animation-duration:{duration}s;animation-delay:{delay}s' d='{d}'/>"
            )
            for x, y, r in DOTS:
                parts.append(
                    f"<circle cx='{left + x}' cy='{top + y}' r='{r}' fill-opacity='{opacity}'/>"
                )
    parts.append("</g></svg>")
    return (
        'url("data:image/svg+xml,'
        + quote("".join(parts), safe="=:/.,-' ").replace("'", "%27").replace(" ", "%20")
        + '")'
    )


# role: (light, dark)
THEMES = {
    "mot": dict(
        page=("#fcf7df", "#11173a"),
        card=("#fffdf4", "#1b2352"),
        sunk=("#f6eecb", "#161d46"),
        line=("#e9dfb4", "#2e3870"),
        ink=("#1c2452", "#fbf3d0"),
        muted=("#5a6084", "#b3b6d3"),
        brand=("#2d3a7a", "#3a4aa0"),
        ledge=("#19214d", "#19214d"),
        on_brand=("#fdf5c4", "#fdf5c4"),
        on_brand_muted=("#e8dfae", "#e8dfae"),
        accent=("#d41c41", "#d41c41"),
        red_swatch=("#d41c41", "#d41c41"),
        pace=("#d41c41", "#d41c41"),
        accent_ledge=("#8a0f2a", "#8a0f2a"),
        on_accent=("#ffffff", "#ffffff"),
        link=("#b8173d", "#ff8c9e"),
        spending=("#a3122f", "#ff8c9e"),
        income=("#11705f", "#6fd8c8"),
        bars=("#4dbdad", "#4dbdad"),
        transport=("#4dbdad", "#4dbdad"),
        income_on_brand=("#9fe3d7", "#9fe3d7"),
        spending_on_brand=("#f7b8c3", "#f7b8c3"),
        neg_on_brand=("#ff8c9e", "#ff8c9e"),
        gold=("#f0b84c", "#f0b84c"),
        brand_ink=("#2d3a7a", "#f0b84c"),
        chart=("#e8a93a", "#f0b84c"),
        other=("#ddd3a6", "#48507f"),
        chart_brand=("#2d3a7b", "#5566c4"),
        scrim=("rgb(17 23 58 / 0.42)", "rgb(8 11 30 / 0.55)"),
        logo=("#f0b84c", "#dc1e44", "#2d3a7a"),
        page_tile=(("#2d3a7a", ".11"), ("#f0b84c", ".07")),
        card_tile=(("#f0b84c", ".16"), ("#f0b84c", ".16")),
    ),
    "dun": dict(
        page=("#f4ead8", "#1a1310"),
        card=("#fbf5ea", "#1f1714"),
        sunk=("#ecdfc8", "#251b17"),
        line=("#e3d3b8", "#2b1f1b"),
        ink=("#2b1d1a", "#e8dcc8"),
        muted=("#6e5a48", "#c9b89c"),
        brand=("#4a2e21", "#5c3a2f"),
        ledge=("#2b1d1a", "#2b1d1a"),
        on_brand=("#fbf5ea", "#f0e4d0"),
        on_brand_muted=("#e8dcc8", "#e8d2b4"),
        accent=("#b5521f", "#b5521f"),
        red_swatch=("#b5521f", "#b5521f"),
        pace=("#b5521f", "#b5521f"),
        accent_ledge=("#7a3412", "#7a3412"),
        on_accent=("#ffffff", "#ffffff"),
        link=("#974224", "#f28f73"),
        spending=("#9c2f1c", "#f28f73"),
        income=("#2858a3", "#8ab8f5"),
        bars=("#b87640", "#b87640"),
        transport=("#b87640", "#b87640"),
        income_on_brand=("#a9c8f5", "#a9c8f5"),
        spending_on_brand=("#f3b983", "#f3b983"),
        neg_on_brand=("#f28f73", "#f2997d"),
        gold=("#e07b3c", "#e07b3c"),
        brand_ink=("#6b3f22", "#f3b983"),
        chart=("#c8662c", "#e07b3c"),
        other=("#c9b89c", "#6e5a48"),
        chart_brand=("#4a2e21", "#8c5a2e"),
        scrim=("rgb(43 29 26 / 0.42)", "rgb(10 6 5 / 0.55)"),
        logo=("#e07b3c", "#a54a2b", "#2b1d1a"),
        page_tile=(("#6e5a48", ".1"), ("#f3b983", ".07")),
        card_tile=(("#f3b983", ".14"), ("#e07b3c", ".22")),
    ),
    # DDO, redesigned 2026-12-14 from Doctor Doom references: cloak green on pale steel-sage
    # (light) or near-black green (dark), clasp gold for the + button with a dark icon (it was
    # glow green, which read as neon), and red only for spending (hand-over section 3).
    "ddo": dict(
        page=("#edf1ea", "#0b1a11"),
        card=("#fafcf8", "#12281a"),
        sunk=("#e1e8de", "#07130c"),
        line=("#cfdacb", "#244530"),
        ink=("#0b1d11", "#e6f4e8"),
        muted=("#46584b", "#9fbaa6"),
        brand=("#0f4823", "#17602f"),
        ledge=("#052410", "#0a3a1a"),
        on_brand=("#e9f7ec", "#e6f4e8"),
        on_brand_muted=("#b5eec1", "#b5eec1"),
        accent=("#c09854", "#caa95b"),  # clasp gold: the glow green read as neon on the buttons
        red_swatch=("#35ca54", "#35ca54"),  # Belanja keeps the glow green in the charts
        pace=("#35ca54", "#35ca54"),  # and so does this month's dashed pace line
        accent_ledge=("#7d5f2a", "#8a6d35"),
        on_accent=("#0b1d11", "#0b1d11"),
        link=("#146b34", "#8be8a0"),
        spending=("#b3261e", "#ff8f80"),
        income=("#1a7a3c", "#6fe38a"),
        bars=("#3a9a5a", "#3fb865"),
        transport=("#6f8794", "#8fa6b2"),  # steel, apart from Belanja's glow green
        income_on_brand=("#b5eec1", "#6fe38a"),
        spending_on_brand=("#ffb3a7", "#ffb3a7"),
        neg_on_brand=("#ffb3a7", "#ffb5a9"),  # dark: #ffb3a7 nudged to 4.5:1 on the brand
        gold=("#c09854", "#caa95b"),
        brand_ink=("#0f4823", "#8fdc9f"),
        chart=("#c09854", "#caa95b"),
        other=("#b4c3b0", "#33603f"),
        chart_brand=("#0f4823", "#4f9c64"),
        scrim=("rgb(11 29 17 / 0.42)", "rgb(4 16 10 / 0.6)"),
        logo=("#c09854", "#35ca54", "#0b1d11"),
        page_tile=(("#46584b", ".055"), ("#35ca54", ".07")),
        card_tile=(("#c09854", ".26"), ("#caa95b", ".26")),  # gold masks in both modes
    ),
    "ff4": dict(
        page=("#fdf3dc", "#021a2e"),
        card=("#fffaf0", "#04263f"),
        sunk=("#f6e6c3", "#03203a"),
        line=("#ead3a2", "#0a3a5c"),
        ink=("#023859", "#fdf3dc"),
        muted=("#3d6683", "#a9c3d6"),
        brand=("#075897", "#075897"),
        ledge=("#023859", "#02304d"),
        on_brand=("#fdf3dc", "#fdf3dc"),
        on_brand_muted=("#bfe8f9", "#bfe8f9"),
        accent=("#c1541f", "#bb5829"),
        red_swatch=("#c1541f", "#bb5829"),
        pace=("#c1541f", "#bb5829"),
        accent_ledge=("#8a3a12", "#8f4214"),
        on_accent=("#ffffff", "#ffffff"),
        link=("#b04512", "#ffb27d"),
        spending=("#b04512", "#ffb27d"),
        income=("#075897", "#76d5f9"),
        bars=("#2ea3dc", "#2ea3dc"),
        transport=("#2ea3dc", "#2ea3dc"),
        income_on_brand=("#7cd8f9", "#7cd8f9"),
        spending_on_brand=("#ffb27d", "#ffc9a3"),
        neg_on_brand=("#ffbf92", "#ffc9a3"),
        gold=("#e5963f", "#e5963f"),
        brand_ink=("#075897", "#76d5f9"),
        chart=("#e59135", "#e59135"),
        other=("#dcbf86", "#2c5b7f"),
        chart_brand=("#075897", "#2e86c4"),
        scrim=("rgb(2 56 89 / 0.42)", "rgb(1 16 28 / 0.6)"),
        logo=("#e59135", "#d6662a", "#023859"),
        page_tile=(("#075897", ".13"), ("#76d5f9", ".1")),
        card_tile=(("#e59135", ".22"), ("#e59135", ".22")),
    ),
}


# Category tints (chip backgrounds) and inks (chip text, icons), light then dark, per theme:
# gold = Makan, teal = Transport and Gaji, red = Belanja, blue = Tagihan, pink = Hiburan,
# mint = Kesehatan and Pemasukan Lain (from the redesign's colour scripts).
CATS = {
    "mot": dict(
        tint=(
            dict(
                gold="#fbe6b5",
                teal="#d3f0eb",
                red="#fbd5dc",
                blue="#dde1f3",
                pink="#fde4ea",
                mint="#dcf5f0",
            ),
            dict(
                gold="#4a3f2a",
                teal="#1d4a52",
                red="#4f2342",
                blue="#2f3a78",
                pink="#4a2a4c",
                mint="#22495a",
            ),
        ),
        ink=(
            dict(
                gold="#8a5a00",
                teal="#11705f",
                red="#a3122f",
                blue="#2d3a7a",
                pink="#b8173d",
                mint="#0e5f51",
            ),
            dict(
                gold="#f0b84c",
                teal="#6fd8c8",
                red="#ff8c9e",
                blue="#b9c2f2",
                pink="#ff8da0",
                mint="#9fe3d7",
            ),
        ),
    ),
    "dun": dict(
        tint=(
            dict(
                gold="#f5dcb8",
                teal="#dbe6f7",
                red="#f6d3c3",
                blue="#e3d9cc",
                pink="#f6dccf",
                mint="#dbe6f7",
            ),
            dict(
                gold="#4a3420",
                teal="#23344f",
                red="#4f2a1f",
                blue="#3d2c25",
                pink="#4a2a22",
                mint="#2a3a52",
            ),
        ),
        ink=(
            dict(
                gold="#7a4a1c",
                teal="#2858a3",
                red="#9c2f1c",
                blue="#4a2e21",
                pink="#974224",
                mint="#1e4f8f",
            ),
            dict(
                gold="#e09060",
                teal="#8ab8f5",
                red="#f28f73",
                blue="#e3c9a6",
                pink="#f28f73",
                mint="#a9c8f5",
            ),
        ),
    ),
    "ddo": dict(
        tint=(
            dict(
                gold="#f1e6c8",
                teal="#dcefdf",
                red="#f6d7d2",
                blue="#e2e6e7",
                pink="#fae4e0",
                mint="#dcefdf",
            ),
            dict(
                gold="#3d3520",
                teal="#173d25",
                red="#4d2220",
                blue="#2f3a3d",
                pink="#4d2220",
                mint="#173d25",
            ),
        ),
        ink=(
            dict(
                gold="#5e4614",
                teal="#1a793b",  # #1a7a3c nudged to 4.5:1 on its tint
                red="#b3261e",
                blue="#0f4823",
                pink="#146b34",
                mint="#11592c",
            ),
            dict(
                gold="#e2c47c",
                teal="#6fe38a",
                red="#ff8f80",
                blue="#c3cbcd",
                pink="#ff8f80",
                mint="#6fe38a",
            ),
        ),
    ),
    "ff4": dict(
        tint=(
            dict(
                gold="#fbe2c2",
                teal="#d4f0fc",
                red="#f9d6c1",
                blue="#d9e6f2",
                pink="#fbe0d2",
                mint="#d4f0fc",
            ),
            dict(
                gold="#4f3a1c",
                teal="#0f4a6a",
                red="#5a2e1c",
                blue="#0d4166",
                pink="#4f2f1f",
                mint="#12455f",
            ),
        ),
        ink=(
            dict(
                gold="#8c4a0e",
                teal="#075897",
                red="#a64012",
                blue="#075897",
                pink="#b04512",
                mint="#023859",
            ),
            dict(
                gold="#e59843",
                teal="#76d5f9",
                red="#ffb27d",
                blue="#b7dcf3",
                pink="#ffb27d",
                mint="#76d5f9",
            ),
        ),
    ),
}

FONTS = {
    "mot": dict(
        display="'Alfa Slab One', 'Headline Stand-in', var(--font-sans)",
        display_weight="400",
        display_adjust="none",
        display_tracking="0",
        display_shadow="none",
        label="'Oswald', var(--font-sans)",
        label_size="13px",
        label_tracking="0.09em",
        mark="'Bangers', var(--font-sans)",
        mark_style="italic",
        mark_size="1.2em",
        mark_tracking="0.03em",
        mark_case="none",
    ),
    "dun": dict(
        display="'Michroma', 'Headline Stand-in', var(--font-sans)",
        display_weight="400",
        display_adjust="0.42",
        display_tracking="0.03em",
        display_shadow="none",
        label="'Syncopate', var(--font-sans)",
        label_size="11.5px",
        label_tracking="0.16em",
        mark="'Michroma', var(--font-sans)",
        mark_style="normal",
        mark_size="1em",
        mark_tracking="0.14em",
        mark_case="uppercase",
    ),
    "ddo": dict(
        display="'Cinzel', 'Headline Stand-in', var(--font-sans)",
        display_weight="900",
        display_adjust="0.5",
        display_tracking="0",
        display_shadow="none",
        label="'Cinzel', var(--font-sans)",
        label_size="13px",
        label_tracking="0.1em",
        mark="'UnifrakturMaguntia', var(--font-sans)",
        mark_style="normal",
        mark_size="1.15em",
        mark_tracking="0",
        mark_case="none",
    ),
    "ff4": dict(
        display="'Shrikhand', 'Headline Stand-in', var(--font-sans)",
        display_weight="400",
        display_adjust="none",
        display_tracking="0",
        display_shadow="0.07em 0.07em 0 #76d5f9",
        label="'Big Shoulders Display', var(--font-sans)",
        label_size="15px",
        label_tracking="0.1em",
        mark="'Yellowtail', var(--font-sans)",
        mark_style="normal",
        mark_size="1.25em",
        mark_tracking="0",
        mark_case="none",
    ),
}


def shadow(t, i, geometry, alpha):
    """A soft shadow in the theme's ink (light), or black (dark, where ink is light)."""
    if i:
        return f"{geometry} rgb(0 0 0 / {min(alpha * 4, 0.45):.2f})"
    ink = THEMES[t]["ink"][0].lstrip("#")
    r, g, b = (int(ink[k : k + 2], 16) for k in (0, 2, 4))
    return f"{geometry} rgb({r} {g} {b} / {alpha})"


def accent_shadow(t, i):
    """A glow in the accent's colour in dark mode; in light mode a plain shadow, no glow."""
    if i:
        return "0 8px 20px color-mix(in srgb, var(--color-plum) 40%, transparent)"
    return shadow(t, i, "0 8px 20px", 0.16)


def colours(t, i):
    p = THEMES[t]

    def g(key):  # the role's value in this mode (0 light, 1 dark)
        return p[key][i]

    lines = (
        [
            f"--page: {g('page')};",
            f"--card: {g('card')};",
            f"--sunk: {g('sunk')};",
            f"--line: {g('line')};",
            f"--ink: {g('ink')};",
            f"--muted: {g('muted')};",
            f"--color-brand: {g('brand')};",
            f"--color-ledge-brand: {g('ledge')};",
            f"--on-brand: {g('on_brand')};",
            f"--color-on-brand-muted: {g('on_brand_muted')};",
            f'--color-plum: {g("accent")}; /* the accent: +, "Tambah catatan" */',
            f"--color-ledge-plum: {g('accent_ledge')};",
            f"--cat-red: {g('red_swatch')}; /* Belanja's swatch: the accent, or its own */",
            f"--pace-line: {g('pace')}; /* this month's dashed pace line: the accent, or its own */",
            f"--on-accent: {g('on_accent')};",
            f"--plum-ink: {g('link')}; /* links */",
            f"--neg: {g('spending')}; /* spending, errors */",
            f"--pos: {g('income')}; /* income */",
            f"--color-teal: {g('bars')}; /* chart bars */",
            f"--transport: {g('transport')}; /* Transport's swatch: the bars' colour, or its own */",
            f"--color-mint: {g('income_on_brand')}; /* income on the brand card */",
            f"--color-blush: {g('spending_on_brand')}; /* Hiburan; soft spending markers */",
            f"--neg-on-brand: {g('neg_on_brand')}; /* spending figures on the brand card */",
            f"--gold: {g('gold')}; /* the sun, avatars, focus */",
            f"--brand-ink: {g('brand_ink')};",
            f"--chart: {g('chart')}; /* the picked or current bar */",
            f"--other: {g('other')}; /* Lainnya */",
            f"--chart-brand: {g('chart_brand')}; /* the brand as a chart colour (Tagihan) */",
            f"--color-scrim: {g('scrim')};",
            f"--shadow-card: {shadow(t, i, '0 8px 24px', 0.08)};",
            f"--shadow-pop: {shadow(t, i, '0 18px 44px', 0.18)};",
            f"--shadow-accent: {accent_shadow(t, i)}; /* under the raised + button */",
        ]
        + [
            f"--cat-{hue}-tint: {CATS[t]['tint'][i][hue]};"
            for hue in ("gold", "teal", "red", "blue", "pink", "mint")
        ]
        + [
            f"--cat-{hue}-ink: {CATS[t]['ink'][i][hue]};"
            for hue in ("gold", "teal", "red", "blue", "pink", "mint")
        ]
        + [
            f"--pattern-tile: {tile(t, *p['page_tile'][i])};",
            f"--pattern-tile-cover: {tile(t, *p['card_tile'][i])};",
        ]
        + (
            [
                f"--pattern-tile-animated: {sparkle_tile(*p['page_tile'][i])};",
                f"--pattern-tile-cover-animated: {sparkle_tile(*p['card_tile'][i])};",
            ]
            if t == "ff4"
            else []
        )
        + [
            f"color-scheme: {'dark' if i else 'light'};",
        ]
    )
    return lines


def block(selector, lines):
    return selector + " {\n" + "\n".join("  " + line for line in lines) + "\n}\n"


HEADERS = {
    "mot": "MOT (Man of Tomorrow): navy, crimson and gold on cream, with a comic halftone of dots.\n  The default theme: these values also apply when <html> has no data-style.",
    "dun": "DUN (Dune): a desert of spice and sand, wind ripples that drift (motion.css).",
    "ddo": "DDO (Doctor Doom): cloak green and clasp gold, glow green for Belanja, red only for spending; Doom's masks drift (pattern.css).",
    "ff4": "FF4 (Fantastic Four, retro sixties): sky blue, deep blue and orange on cream, atomic stars.\n  Its orange accent is a shade deeper than the hand-over's, so white text on it reaches 4.5:1.",
}

for t in THEMES:
    root = ":root, :root[data-style='mot']" if t == "mot" else f":root[data-style='{t}']"
    light = root
    dark_media = (
        ":root:not([data-theme='light'])"
        if t == "mot"
        else f":root[data-style='{t}']:not([data-theme='light'])"
    )
    dark_set = (
        ":root[data-theme='dark']" if t == "mot" else f":root[data-style='{t}'][data-theme='dark']"
    )
    f = FONTS[t]
    logo = THEMES[t]["logo"]
    fonts = [
        f"--font-display: {f['display']};",
        f"--display-weight: {f['display_weight']};",
        f"--display-adjust: {f['display_adjust']};",
        f"--display-tracking: {f['display_tracking']};",
        f"--display-shadow: {f['display_shadow']};",
        f"--font-label: {f['label']};",
        f"--label-size: {f['label_size']};",
        f"--label-tracking: {f['label_tracking']};",
        f"--font-mark: {f['mark']};",
        f"--mark-style: {f['mark_style']};",
        f"--mark-size: {f['mark_size']};",
        f"--mark-tracking: {f['mark_tracking']};",
        f"--mark-case: {f['mark_case']};",
        f"--logo-sun: {logo[0]};",
        f"--logo-stripe: {logo[1]};",
        f"--logo-inner: {logo[2]};",
        f"--on-gold: {logo[2]}; /* the theme's dark ink, on gold in light and dark */",
    ]
    text = (
        "/*\n  "
        + HEADERS[t]
        + "\n\n  Token values only (redesign hand-over, sections 3 to 5): every component reads these\n  names, so one set of components serves all four themes in light and dark. Generated from\n  one table so each theme sets the same tokens; every text pairing meets WCAG AA.\n*/\n"
    )
    text += block(light, fonts + colours(t, 0))
    text += (
        "\n@media (prefers-color-scheme: dark) {\n"
        + "\n".join("  " + line for line in block(dark_media, colours(t, 1)).splitlines())
        + "\n}\n\n"
    )
    text += block(dark_set, colours(t, 1))
    (OUT / f"theme-{t}.css").write_text(text)
    print("wrote", t, len(text.splitlines()))

# The sheet's tokens, light mode only, as six-digit hex without '#'. `link` is there because
# the accent itself is too light for text on the sheet's light cells; the web uses it the same way.
SHEET_TOKENS = (
    "page",
    "card",
    "sunk",
    "line",
    "ink",
    "muted",
    "brand",
    "ledge",
    "on_brand",
    "on_brand_muted",
    "accent",
    "on_accent",
    "link",
)
SHEET_COLOURS = Path(__file__).resolve().parents[2] / "src/ava/sheet/render/sheet_colours.json"
sheet_colours = {
    t: {name: THEMES[t][name][0].lstrip("#").upper() for name in SHEET_TOKENS} for t in THEMES
}
SHEET_COLOURS.write_text(json.dumps(sheet_colours, indent=2) + "\n")
print("wrote", SHEET_COLOURS.name)

# The sign-in code email's look per theme (D96), light mode only: the email's colours, the
# logo's three colours, and the fonts by family name (an email can't load the web's fonts,
# so it names them first and falls back). src/ava/signin/email_html.py reads this file,
# and scripts/render_email_logo.py draws each theme's logo from it.
EMAIL_THEMES = Path(__file__).resolve().parents[2] / "src/ava/signin/email_themes.json"


def family(stack):
    """The first family of a CSS font stack: 'Bangers' from "'Bangers', var(--font-sans)"."""
    return stack.split(",")[0].strip().strip("'")


email_themes = {
    t: dict(
        page=THEMES[t]["sunk"][0],
        card=THEMES[t]["card"][0],
        line=THEMES[t]["line"][0],
        ink=THEMES[t]["ink"][0],
        muted=THEMES[t]["muted"][0],
        highlight=CATS[t]["tint"][0]["gold"],
        logo=dict(zip(("sun", "stripe", "inner"), THEMES[t]["logo"], strict=True)),
        display_font=family(FONTS[t]["display"]),
        mark_font=family(FONTS[t]["mark"]),
        mark_style=FONTS[t]["mark_style"],
        mark_size=FONTS[t]["mark_size"],
        mark_tracking=FONTS[t]["mark_tracking"],
        mark_case=FONTS[t]["mark_case"],
    )
    for t in THEMES
}
EMAIL_THEMES.write_text(json.dumps(email_themes, indent=2) + "\n")
print("wrote", EMAIL_THEMES.name)
