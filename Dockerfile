# Two images from one file, both run as a non-root user:
#   pipeline (compose.yaml): the ava-pipeline command, Alembic and dbt;
#   app (ops/deploy/compose.prod.yaml): the same, plus the built web page, to run
#   Ava (`ava serve`), the bot (`ava-bot run`) and the web back end (`ava-web run`).
# BuildKit builds only the stages a target needs, so `pipeline` never runs npm.
# Base images are pinned by digest (D38, rule 15); the tag beside it is for reading.

FROM node:24-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS web-build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS pipeline

COPY --from=ghcr.io/astral-sh/uv:0.13.1@sha256:4a1f3666816dafadd20ceb71eac9a7d56d7ef30279f7d64048519ab901ada336 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app
# Everything that doesn't depend on Yosan's code comes first, so a code-only change (most
# deploys) reuses these layers and only the last few run: the user and the data folders,
# the dependencies (compiled to bytecode once, here), and DuckDB's ICU extension.
# Volumes mounted at /app/data (attachment files, the warehouse) start as copies of these
# folders, owner included. Without them, a new volume is root's and the app can't write.
RUN useradd --uid 1000 --create-home app \
    && mkdir -p /app/data/files /app/data/deletion-list \
    && chown -R app:app /app/data
# Only the two files that decide the libraries: anything else copied here would rebuild
# this layer, the largest one, whenever it changed.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# DuckDB needs its ICU extension to pin the warehouse to UTC. Installed now, so a run
# never downloads code (the Linux build fetches it on first use otherwise).
USER app
RUN python -c "import duckdb; duckdb.execute('INSTALL icu')"
USER root
# pyproject.toml names README.md as the package's description, so Yosan's own install needs it.
COPY README.md alembic.ini ./
COPY migrations ./migrations
COPY src ./src
COPY transform ./transform
# Only Yosan's own package now; recompiling every dependency's bytecode here took minutes
# on the server on each deploy. dbt writes its target/ and logs/ inside the project.
RUN UV_COMPILE_BYTECODE=0 uv sync --locked --no-dev \
    && chown -R app:app /app/transform
USER app

FROM pipeline AS app
COPY --from=web-build --chown=app:app /web/dist /app/web/dist
ENV WEB_STATIC_DIR=/app/web/dist \
    AVA_FILES_DIR=/app/data/files
