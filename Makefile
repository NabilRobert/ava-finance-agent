# The one command CI and the hooks share: `make check`. Each slice adds its
# own checks here (ruff, pyright, pytest, dbt) as the code arrives.
BASE ?= origin/main

.PHONY: check commits secrets hooks

check: commits secrets

# Every commit this branch adds on top of main.
commits:
	python3 scripts/check_commits.py --range $(BASE)..HEAD

# Every commit in the history, not only the last one.
secrets:
	gitleaks git --no-banner --redact .

# Run once per clone: points git at the repo's hooks in .githooks.
hooks:
	git config core.hooksPath .githooks
