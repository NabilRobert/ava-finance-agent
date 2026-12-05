# The marts in BigQuery

The same dbt project builds the same marts in BigQuery's free sandbox
(ADR-001, D29). Only synthetic data goes there: the load refuses a warehouse
holding any owner the synthetic world didn't make. Arthur runs these steps
on his own machine; CI never talks to Google.

## Once

1. **A project with the sandbox.** Open the BigQuery page of the Google
   Cloud console, create a project, and stay on the sandbox: no card, no
   billing account. Note the project id.
2. **Sign in.** This saves a login for libraries on this Mac only; there is
   no key file to lose:

   ```bash
   gcloud auth application-default login
   ```

3. **The extra libraries** (Google's, kept out of the Docker images):

   ```bash
   uv sync --extra bigquery
   ```

4. **The project id** in `.env`: `AVA_BIGQUERY_PROJECT=<project id>`.
5. **The datasets**, with Terraform (`ava_raw` and `ava_marts`):

   ```bash
   cd ops/terraform && terraform init && terraform apply -var project_id=<project id>
   ```

   The state file stays in `ops/terraform/` and out of git: it names the project.

## Each time

1. **Synthetic data with an owner list.** `ava-pipeline generate` writes
   `data/synthetic_owners.json`. A warehouse filled before that list existed
   is refused, so start clean:

   ```bash
   rm -f data/warehouse.duckdb && docker compose down -v && docker compose up pipeline
   ```

   The sandbox drops partitions older than 60 days, so the generated days
   must be recent (`--start` in `compose.yaml`).
2. **Load, build, compare:**

   ```bash
   uv run ava-pipeline bigquery load
   ```

   ```bash
   uv run ava-pipeline bigquery build
   ```

   ```bash
   uv run ava-pipeline bigquery compare
   ```

   `compare` prints each table with "same" or "DIFFERENT" and fails on
   any difference.

## Cost

$0. Load jobs are free, the marts are a few megabytes against the
sandbox's 10 GB, and a full build reads far less than its 1 TB a month.

## When something is wrong

- **"no Google sign-in found":** run the sign-in step again.
- **A quota project warning or a 403 on the first call:** run
  `gcloud auth application-default set-quota-project <project id>`.
- **"the warehouse holds owners or rows the synthetic world didn't make":**
  the warehouse holds rows from outside the synthetic world. Start clean as
  above; never edit the owner list by hand.
- **`compare` finds fewer rows in `fct_requests`:** its oldest days are past
  the sandbox's 60 days. Generate recent data and load again.
- **Removing everything:** `terraform destroy -var project_id=<project id>`
  deletes both datasets and their tables.
