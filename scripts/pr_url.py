"""Prints a GitHub compare link that opens a pull request with its title and
description already filled in, so creating it is one click.

    python3 scripts/pr_url.py --branch docs/x --title "docs: ..." --body-file pr.md

The description must end with the Claude Code line, and the whole link must
stay under GitHub's limit, or GitHub silently drops the fields.
"""

import argparse
import sys
from urllib.parse import quote

REPOSITORY = "NabilRobert/ava-finance-agent"
BASE_BRANCH = "main"
MAX_URL_LENGTH = 8000  # GitHub drops the title and body from longer links
REQUIRED_LAST_LINE = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"


def build_url(branch: str, title: str, body: str) -> str:
    """Builds the compare link with the title and body URL-encoded."""
    compare = f"https://github.com/{REPOSITORY}/compare/{BASE_BRANCH}...{quote(branch)}"
    return (
        f"{compare}?expand=1&title={quote(title, safe='')}&body={quote(body, safe='')}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--body-file", required=True)
    arguments = parser.parse_args()

    with open(arguments.body_file, encoding="utf-8") as body_file:
        body = body_file.read().strip()
    if not body.endswith(REQUIRED_LAST_LINE):
        print(f"The description must end with: {REQUIRED_LAST_LINE}", file=sys.stderr)
        return 1

    url = build_url(arguments.branch, arguments.title, body)
    if len(url) > MAX_URL_LENGTH:
        print(
            f"The link is {len(url)} characters; GitHub drops the fields past "
            f"{MAX_URL_LENGTH}. Shorten the description.",
            file=sys.stderr,
        )
        return 1
    print(url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
