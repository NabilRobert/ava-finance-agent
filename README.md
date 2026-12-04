# ava-finance-agent

Ava is a document and question agent for personal and small-business
finances. This repo holds Ava and the observability pipeline that watches
it: an hourly ingest of Ava's request metadata into a warehouse, dbt marts,
quality checks, a dashboard and a failure classifier. The pipeline sees
metadata only, never documents or amounts.

The plan lives on the `docs/planning` branch until it merges; code arrives
slice by slice ([slice plan](docs/planning/slice-plan.md)).

## Layout

| Path | What it holds |
|---|---|
| `docs/planning/` | The plan: problem, requirements, measurements, design, decisions, slices |
| `scripts/` | Repo tooling: the commit-message check and the pull request link helper |
| `.githooks/` | Hooks that run the checks before a commit exists |
| `.github/` | CI and the pull request template |

## Run the checks

```bash
make hooks   # once per clone
make check   # what CI runs
```

## How changes land

- Branch from an up-to-date `origin/main`, named `<type>/<topic>`
  (`feat/ingest`, `docs/guide`); never commit to `main`.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/):
  `type(scope): subject`, lower case, imperative, at most 72 characters,
  with the Co-Authored-By footer. The commit-msg hook and CI both check it.
- `make check` passes before every commit and push.
- A pull request opens from a prefilled link, so its title and description
  are already in place:

  ```bash
  python3 scripts/pr_url.py --branch feat/ingest --title "feat: ..." --body-file pr.md
  ```

- Pull requests merge with a merge commit; branches are kept after merging.
