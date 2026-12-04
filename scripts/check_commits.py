"""Checks commit messages against the repo's commit rules.

Used two ways: the commit-msg hook checks one message file before a commit
exists, and CI checks every commit a branch adds on top of main. Plain code
rather than commitlint: commitlint needs Node, and it would still need a
custom rule for the Co-Authored-By footer.

    python3 scripts/check_commits.py --file .git/COMMIT_EDITMSG
    python3 scripts/check_commits.py --range origin/main..HEAD
"""

import argparse
import re
import subprocess
import sys

ALLOWED_TYPES = (
    "feat",
    "fix",
    "docs",
    "test",
    "refactor",
    "perf",
    "build",
    "ci",
    "chore",
)
# The Conventional Commits habit, and what GitHub shows untruncated.
MAX_SUBJECT_LENGTH = 72
REQUIRED_FOOTER = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
SUBJECT_PATTERN = re.compile(
    rf"^({'|'.join(ALLOWED_TYPES)})(\([a-z0-9-]+\))?!?: (?P<text>.+)$"
)


def find_problems(message: str) -> list[str]:
    """Returns what's wrong with one commit message; empty means it passes."""
    lines = message.strip().splitlines()
    if not lines:
        return ["the message is empty"]
    subject = lines[0]
    problems: list[str] = []
    match = SUBJECT_PATTERN.match(subject)
    if match is None:
        problems.append(
            f"the subject must be 'type(scope): text' with a type from {ALLOWED_TYPES}"
        )
    else:
        text = match.group("text")
        if text[0] != text[0].lower():
            problems.append("the subject text must start in lower case")
        if text.endswith("."):
            problems.append("the subject must not end with a full stop")
    if len(subject) > MAX_SUBJECT_LENGTH:
        problems.append(
            f"the subject is {len(subject)} characters; keep it to {MAX_SUBJECT_LENGTH}"
        )
    if REQUIRED_FOOTER not in message:
        problems.append(f"the message must end with the footer '{REQUIRED_FOOTER}'")
    return problems


def messages_in_range(revision_range: str) -> list[tuple[str, str]]:
    """Returns (short hash, message) for each non-merge commit in the range.

    Merge commits are skipped: GitHub writes their subjects when a PR merges.
    """
    hashes = subprocess.run(
        ["git", "rev-list", "--no-merges", revision_range],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    commits: list[tuple[str, str]] = []
    for commit_hash in hashes:
        message = subprocess.run(
            ["git", "log", "-1", "--format=%B", commit_hash],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        commits.append((commit_hash[:7], message))
    return commits


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", help="a commit message file (the commit-msg hook)")
    source.add_argument("--range", help="a revision range, e.g. origin/main..HEAD (CI)")
    arguments = parser.parse_args()

    if arguments.file:
        with open(arguments.file, encoding="utf-8") as message_file:
            commits = [("new commit", message_file.read())]
    else:
        commits = messages_in_range(arguments.range)

    failed = 0
    for label, message in commits:
        for problem in find_problems(message):
            print(f"{label}: {problem}", file=sys.stderr)
            failed += 1
    if failed:
        print(
            "Fix the message (README, 'How changes land') and commit again.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
