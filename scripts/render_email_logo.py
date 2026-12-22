"""Renders the sign-in code email's logo, `src/ava/signin/email_logo.png` (D96).

Email clients don't show SVG, so the email carries the logo as a PNG. This draws the web
app's own mark in the default (MOT) theme: the kite from `AvaKite.vue` in front of its
poster sun, beside "Yosan" in the wordmark face, and photographs it with headless Chrome
at three times the size the email shows it, so it stays sharp on a phone. Run it again
when the logo changes, and commit the PNG it writes:

    cd web && npm ci && cd ..
    uv run python scripts/render_email_logo.py

The kite's shape is read from `AvaKite.vue`, so the two can't drift apart.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KITE_VUE = REPO_ROOT / "web/src/components/brand/AvaKite.vue"
FONTS = REPO_ROOT / "web/node_modules/@fontsource"
WORDMARK_FONT = FONTS / "bangers/files/bangers-latin-400-normal.woff2"
OUTPUT = REPO_ROOT / "src/ava/signin/email_logo.png"
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# The MOT theme's tokens (web/src/theme-mot.css): the card the logo sits on, the ink, and
# the sun's three colours.
CARD = "#fffdf4"
INK = "#1c2452"
SUN = "#f0b84c"
STRIPE = "#dc1e44"
INNER = "#2d3a7a"

# CSS pixels, as the email shows it (email_html.py: LOGO_WIDTH and LOGO_HEIGHT); Chrome
# draws three device pixels for each.
WIDTH, HEIGHT = 196, 44
SCALE = 3

PAGE = """<!doctype html>
<html><head><style>
@font-face {{ font-family: Bangers; src: url("{font}"); }}
html, body {{ margin: 0; background: {card}; }}
.logo {{ width: {width}px; height: {height}px; display: flex; align-items: center;
  justify-content: center; gap: 8px; color: {ink}; }}
.logo svg {{ width: 72px; height: auto; }}
.mark {{ font-family: Bangers; font-style: italic; font-size: 31px; letter-spacing: 0.03em;
  line-height: 1; }}
</style></head><body><div class="logo">
<svg viewBox="0 0 120 48" fill="currentColor">
  <clipPath id="sun"><circle cx="60" cy="25" r="21"/></clipPath>
  <circle cx="60" cy="25" r="21" fill="{sun}"/>
  <g clip-path="url(#sun)" fill="{stripe}">
    <rect x="0" y="32" width="120" height="2.2"/><rect x="0" y="36.2" width="120" height="3"/>
    <rect x="0" y="41.2" width="120" height="5"/>
  </g>
  <path fill-rule="evenodd" d="{kite}"/>
  <path fill-rule="evenodd" d="{kite}" clip-path="url(#sun)" fill="{inner}"/>
</svg><span class="mark">Yosan</span></div></body></html>
"""


def read_kite_path() -> str:
    """The kite's SVG path, joined from the string pieces of KITE_PATH in AvaKite.vue."""
    source = KITE_VUE.read_text(encoding="utf-8")
    found = re.search(r"const KITE_PATH =\s*((?:'[^']*'\s*\+?\s*)+)", source)
    if found is None:
        sys.exit(f"KITE_PATH is not in {KITE_VUE}: update read_kite_path to match it")
    return "".join(re.findall(r"'([^']*)'", found.group(1)))


def render(page: str) -> None:
    """Photographs `page` with headless Chrome into OUTPUT."""
    with tempfile.TemporaryDirectory() as folder:
        html = Path(folder) / "logo.html"
        html.write_text(page, encoding="utf-8")
        command = [
            str(CHROME),
            "--headless",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--force-device-scale-factor={SCALE}",
            f"--window-size={WIDTH},{HEIGHT}",
            f"--screenshot={OUTPUT}",
            html.as_uri(),
        ]
        # Chrome at its fixed install path, with arguments built here: nothing from outside.
        subprocess.run(command, check=True, capture_output=True)  # noqa: S603


def main() -> None:
    if not WORDMARK_FONT.exists():
        sys.exit(f"{WORDMARK_FONT} is missing: run `npm ci` in web/ first")
    if not CHROME.exists():
        sys.exit(f"Chrome isn't at {CHROME}: install it, or point CHROME at it")
    page = PAGE.format(
        font=WORDMARK_FONT.as_uri(),
        card=CARD,
        ink=INK,
        sun=SUN,
        stripe=STRIPE,
        inner=INNER,
        width=WIDTH,
        height=HEIGHT,
        kite=read_kite_path(),
    )
    render(page)
    print(f"wrote {OUTPUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
