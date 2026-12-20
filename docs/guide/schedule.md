# The flow on a schedule: Dagster's hourly and nightly jobs

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Dagster runs the pipeline (D7); `make dagster` starts it with its UI on
http://127.0.0.1:3000. The jobs are in `src/pipeline/orchestration/definitions.py`.
On the server it runs in two containers (`ops/deploy/compose.prod.yaml`):
`pipeline-code` holds the code and runs the jobs, and `pipeline`, the daemon, keeps
time and reaches it through `ops/dagster/workspace.yaml`.

```mermaid
flowchart LR
    subgraph hourly["hourly, at 5 past"]
        raw["assets.py: ava_raw_tables<br/>(the ingest)"] --> dbt["assets.py: ava_dbt_models<br/>(dbt build, tests as checks)"]
        dbt --> health["assets.py: pipeline_health<br/>(failure spike)"]
    end
    subgraph nightly["nightly, 03:00 Jakarta"]
        rewrite["assets.py: lake_rewrite<br/>(ingest/compaction.py)"] --> audit["assets.py: deletion_audit<br/>(ingest/audit.py)"]
    end
    hourly -- failed --> sensor["definitions.py: alert_on_failed_run"]
    nightly -- failed --> sensor
    sensor --> telegram["alerts.py: TelegramAlerts<br/>(the admin only)"]
    health --> telegram
```

1. **The ingest** (`assets.py: ava_raw_tables`) runs the same `ingest` as
   `ava-pipeline ingest`. Its assets are named `ava/raw_*`, the dbt sources'
   names, so Dagster draws the lineage from Yosan's tables to every mart.
2. **dbt** (`ava_dbt_models`) is dagster-dbt's `dbt build`: each model is an
   asset and each dbt test an asset check. A failed block check fails the step
   and skips what depends on it; a warn check is sent as an alert and the run
   carries on.
3. **The health check** (`pipeline_health`, with `health.py`) alerts when the
   newest hour fails at twice the 7-day normal. It doesn't alert on a quiet
   source: quiet hours are normal at night, and the heartbeats say whether Yosan
   is up (D26 addendum). `alerts.py: AlertLog` holds back a repeat of the same alert for
   4 hours.
4. **Retries** (`resources.py`): a lost connection, a timeout or a locked file
   retries 3 times, from 30 s and doubling; anything else (bad data, a failed
   check) fails at once (`retrying_only_self_healing`).
5. **Nightly**, `compaction.py: rewrite_lake` turns each closed day of the lake
   into one file without deleted owners' rows, and `audit.py: count_leftovers`
   counts what deletion should have removed; any count above 0 fails the run.
6. **A failed run**, after its retries, triggers `alert_on_failed_run`, which
   sends the admin one message naming the job, the failed steps and the error
   types (never an error's text). `ava-pipeline alert-test` sends one on purpose.
