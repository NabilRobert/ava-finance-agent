# The one command CI and the hooks share: `make check`.
BASE ?= origin/main
TEST_DB_PORT = 55450
TEST_WORKERS ?= auto

.PHONY: check commits secrets lint types tests schema-check hooks test-db dagster web evals

check: commits secrets lint types tests

# Every commit this branch adds on top of main.
commits:
	python3 scripts/check_commits.py --range $(BASE)..HEAD

# Every commit in the history, not only the last one.
secrets:
	gitleaks git --no-banner --redact .

# Formatting, then lint with the complexity rules (C901, PLR09xx) on.
lint:
	uv run --frozen ruff format --check .
	uv run --frozen ruff check .

types:
	uv run --frozen pyright

# In parallel, one pytest-xdist worker per CPU by default (`make tests TEST_WORKERS=0` runs
# them in one process). Each worker makes its own databases (tests/conftest.py). worksteal:
# a worker that runs out takes queued tests from a busy one (the dbt and Dagster tests take
# 10-45 s each).
tests:
	uv run --frozen pytest -n $(TEST_WORKERS) --dist worksteal

# The Table definitions against the database the migrations build (alembic check). Part of
# `tests` too; this runs it alone, for a quick look after writing a migration.
schema-check:
	uv run --frozen pytest tests/repo/test_schema_drift.py

# The Vue app's checks, as CI's web job runs them (needs Node 24).
web:
	cd web && npm ci && npm run check

# Run once per clone: points git at the repo's hooks in .githooks.
hooks:
	git config core.hooksPath .githooks

# A throwaway Postgres for the tests, on localhost only. Stop it with `docker rm -f ava-test-db`.
test-db:
	docker run -d --name ava-test-db -p 127.0.0.1:$(TEST_DB_PORT):5432 \
		-e POSTGRES_HOST_AUTH_METHOD=trust pgvector/pgvector:pg16

# The hourly and nightly jobs with Dagster's UI on http://127.0.0.1:3000 (D7). Stop with Ctrl-C.
dagster:
	mkdir -p data/dagster
	cp ops/dagster/dagster.yaml data/dagster/dagster.yaml
	DAGSTER_HOME=$(CURDIR)/data/dagster uv run --frozen dagster dev \
		-m pipeline.orchestration.definitions -h 127.0.0.1 -p 3000

# The offline suite against this machine's Ava (D34): real, priced model calls under the $3
# cap, each case asked 3 times. Then gate it: uv run python -m evals compare BASE NEW.
evals:
	uv run --frozen python -m evals run --epochs 3
