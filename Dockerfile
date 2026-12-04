# The pipeline's image: the ava-pipeline command, Alembic and dbt, run as a non-root user.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.1 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app
# Dependencies first, so a code change doesn't reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
COPY transform ./transform
RUN uv sync --locked --no-dev \
    && useradd --uid 1000 --create-home app \
    # dbt writes its target/ and logs/ inside the project.
    && chown -R app:app /app/transform

USER app
# DuckDB needs its ICU extension to pin the warehouse to UTC. Installed now, so a
# run never downloads code (the Linux build fetches it on first use otherwise).
RUN python -c "import duckdb; duckdb.execute('INSTALL icu')"
