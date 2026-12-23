"""Renders the sign-in code email's logos, `src/ava/signin/email_logo_<theme>.png` (D96).

Email clients don't show SVG, so the email carries its theme's logo as a PNG. For each of
the web's four themes this draws the app's own mark: the kite from `AvaKite.vue` in front
of its poster sun, in the theme's colours, beside "Yosan" in the theme's wordmark face. It
photographs that with headless Chrome at three times the size the email shows it, so it
stays sharp on a phone, then trims it to the mark. Run it again when a logo changes, and
commit the PNGs it writes:

    cd web && npm ci && python3 scripts/make_themes.py src && cd ..
    uv run python scripts/render_email_logo.py

The colours and fonts come from `src/ava/signin/email_themes.json`, which
`web/scripts/make_themes.py` writes from the themes' own table, and the kite's shape is
read from `AvaKite.vue`, so nothing here can drift from the web app.
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

REPO_ROOT = Path(__file__).resolve().parent.parent
KITE_VUE = REPO_ROOT / "web/src/components/brand/AvaKite.vue"
FONTS = REPO_ROOT / "web/node_modules/@fontsource"
THEMES_FILE = REPO_ROOT / "src/ava/signin/email_themes.json"
OUTPUT = REPO_ROOT / "src/ava/signin"
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# CSS pixels: a canvas wider than any wordmark, trimmed afterwards to the mark plus PADDING.
CANVAS_WIDTH, HEIGHT = 320, 44
SCALE = 3  # device pixels per CSS pixel
PADDING = 4 * SCALE
WORDMARK_PX = 26  # AvaWordmark's "lg" size; each theme's mark_size scales it

PAGE = """<!doctype html>
<html><head><style>
@font-face {{ font-family: Mark; src: url("{font}"); }}
html, body {{ margin: 0; background: {card}; }}
.logo {{ width: {width}px; height: {height}px; display: flex; align-items: center;
  justify-content: center; gap: 8px; color: {ink}; }}
.logo svg {{ width: 72px; height: auto; }}
.mark {{ font-family: Mark; font-style: {mark_style}; font-size: calc({size}px * {scale});
  letter-spacing: {tracking}; text-transform: {case}; line-height: 1; }}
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


def font_file(family: str) -> Path:
    """The fontsource file for a family: 'Alfa Slab One' is alfa-slab-one's latin face."""
    folder = family.lower().replace(" ", "-")
    path = FONTS / folder / "files" / f"{folder}-latin-400-normal.woff2"
    if not path.exists():
        sys.exit(f"{path} is missing: run `npm ci` in web/ first")
    return path


def page_for(theme: dict[str, object], kite: str) -> str:
    """The logo of one theme, as a page for Chrome to photograph."""
    logo = theme["logo"]
    if not isinstance(logo, dict):
        sys.exit(f"{THEMES_FILE} has no logo colours: rerun web/scripts/make_themes.py")
    colours: dict[str, str] = {str(key): str(value) for key, value in logo.items()}
    return PAGE.format(
        font=font_file(str(theme["mark_font"])).as_uri(),
        card=theme["card"],
        ink=theme["ink"],
        width=CANVAS_WIDTH,
        height=HEIGHT,
        mark_style=theme["mark_style"],
        size=WORDMARK_PX,
        scale=str(theme["mark_size"]).removesuffix("em"),
        tracking=theme["mark_tracking"],
        case=theme["mark_case"],
        sun=colours["sun"],
        stripe=colours["stripe"],
        inner=colours["inner"],
        kite=kite,
    )


def photograph(page: str, output: Path) -> None:
    """Photographs `page` with headless Chrome into `output`."""
    with tempfile.TemporaryDirectory() as folder:
        html = Path(folder) / "logo.html"
        html.write_text(page, encoding="utf-8")
        command = [
            str(CHROME),
            "--headless",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--force-device-scale-factor={SCALE}",
            f"--window-size={CANVAS_WIDTH},{HEIGHT}",
            f"--screenshot={output}",
            html.as_uri(),
        ]
        # Chrome at its fixed install path, with arguments built here: nothing from outside.
        subprocess.run(command, check=True, capture_output=True)  # noqa: S603


def trim(output: Path) -> None:
    """Cuts the canvas down to the mark, keeping the full height so every logo lines up."""
    image = Image.open(output).convert("RGB")
    background = Image.new("RGB", image.size, image.getpixel((0, 0)))
    box = ImageChops.difference(image, background).getbbox()
    if box is None:
        sys.exit(f"{output} came out blank: check the font and Chrome")
    left = max(box[0] - PADDING, 0)
    right = min(box[2] + PADDING, image.width)
    image.crop((left, 0, right, image.height)).save(output, optimize=True)


def main() -> None:
    if not CHROME.exists():
        sys.exit(f"Chrome isn't at {CHROME}: install it, or point CHROME at it")
    themes: dict[str, dict[str, object]] = json.loads(THEMES_FILE.read_text(encoding="utf-8"))
    kite = read_kite_path()
    for name, theme in themes.items():
        output = OUTPUT / f"email_logo_{name}.png"
        photograph(page_for(theme, kite), output)
        trim(output)
        print(f"wrote {output.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
