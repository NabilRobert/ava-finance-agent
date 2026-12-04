# Learning Plan: Architecture, Data Engineering, AI Engineering, AI Infrastructure

Updated 2026-12-03. Everything below is free. The Python basics certificate is an optional side track at the end, because it proves little for these roles.

## Progress
- **Done (Dec 3):** Anthropic Academy, Building with the Claude API.
- **Next on the list:** Anthropic Academy, AI Fluency: Framework & Foundations (https://anthropic.skilljar.com/). The catalog has several AI Fluency variants; this is the base one. Check the course page for how the certificate is issued.
- **Still open in Week 1:**
  - one-page Ava design doc plus 2 ADRs (draft is in the project as `ava_design_doc.md`, waiting on real Ava details);
  - Ousterhout design ideas.

## How the four tracks fit together
One flagship project ties them together: the **Ava observability pipeline**. It takes agent run data to a warehouse, then to a dashboard, then to LLM failure analysis, and runs in containers with tracing. Each track feeds it, and each produces proof you can show.

| Track | What it proves | Credential (free) | Proof you build |
|---|---|---|---|
| Architecture | You can design and defend systems | None worth taking | Design doc and ADRs for Ava: data flow, failure modes, backfill strategy, what breaks at 10x |
| Data engineering | You can build reliable pipelines | [Data Engineering Zoomcamp](https://github.com/DataTalksClub/data-engineering-zoomcamp) (live cohort only) | Ingest, warehouse, dbt, quality checks, orchestration, dashboard; reused as the Zoomcamp capstone |
| AI engineering | You can build and measure LLM systems | [Anthropic Academy](https://anthropic.skilljar.com/), [Hugging Face Agents course](https://huggingface.co/learn/agents-course) | Failure classifier or agent with an eval set; accuracy, cost and latency numbers |
| AI infrastructure and observability | You can run, serve and monitor AI systems in production | [Linux Foundation LFS158](https://www.credly.com/org/the-linux-foundation/badge/lfs158-introduction-to-kubernetes) (free badge) | Ava stack in Docker Compose with OpenTelemetry tracing; a small open model served and benchmarked (latency, throughput, cost per request); TCP/DNS/timeout failure-mode notes |

Certificates are cheap supporting signals. For these roles the repo, the design doc and the measured results carry more weight.

## Credentials: what is true and what to verify
- **Data Engineering Zoomcamp:** free, 9 weeks.
  - The certificate exists only in the live cohort (homework plus a peer-reviewed capstone); self-paced study gives none.
  - Next cohort expected January 2027 (mid-January per the logistics page). Confirm the exact start date on the repo before you register: https://github.com/DataTalksClub/data-engineering-zoomcamp
  - Logistics: https://datatalks.club/docs/courses/zoomcamp-logistics/before-you-start/
- **Anthropic Academy:** free, self-paced, certificate on completion, on Skilljar: https://anthropic.skilljar.com/ (hub: https://www.anthropic.com/learn).
  - Course count differs between sources (13 to 22), so check the live catalog.
  - Completed: Building with the Claude API. Next: AI Fluency: Framework & Foundations. Optional after that: Introduction to Model Context Protocol (developer track).
- **Hugging Face AI Agents course:** free certificate: https://huggingface.co/learn/agents-course
  - The fundamentals certificate needs Unit 1 plus 80% on its quiz.
  - The full certificate needs the final challenge (an agent scoring 30% or more on the benchmark).
- **DeepLearning.AI "Evaluating AI Agents":** free during the platform beta (about 2h16m); check current free-access terms on the course page: https://www.deeplearning.ai/short-courses/
- **LLM Zoomcamp (optional):** certificate only in a live cohort with a capstone. Schedule: https://courses.datatalks.club/llm-zoomcamp-2026
- **Linux Foundation LFS158 Introduction to Kubernetes:** free; a Credly badge for a 70% pass on the final exam (a badge, not a formal certificate): https://www.credly.com/org/the-linux-foundation/badge/lfs158-introduction-to-kubernetes
- **Architecture/distributed systems:** no certificate. MIT 6.5840 has notes only (no lecture videos): https://pdos.csail.mit.edu/6.824/schedule.html

## Resources by topic
| Topic | Resource |
|---|---|
| System design | [System Design Primer](https://github.com/donnemartin/system-design-primer) (scaling, caching, queues, consistency; use for concepts, not current tooling) |
| Design philosophy | [John Ousterhout, "A Philosophy of Software Design" talk](https://www.youtube.com/results?search_query=John+Ousterhout+A+Philosophy+of+Software+Design) (search link; pick the Google Talks upload) |
| Databases | [CMU 15-445 (Andy Pavlo)](https://15445.courses.cs.cmu.edu/); use the most recent playlist on the CMU-DB YouTube channel. [PostgreSQL EXPLAIN docs](https://www.postgresql.org/docs/current/using-explain.html) |
| Testing | [pytest docs](https://docs.pytest.org/) |
| Warehouse and transforms | [DuckDB docs](https://duckdb.org/docs/), [dbt docs](https://docs.getdbt.com/) |
| Containers | [Docker Compose docs](https://docs.docker.com/compose/) |
| Orchestration (pick one) | [Prefect](https://docs.prefect.io/) or [Dagster](https://docs.dagster.io/), or cron plus GitHub Actions |
| Tracing | [OpenTelemetry Python docs](https://opentelemetry.io/docs/languages/python/) |
| Model serving | [vLLM docs](https://docs.vllm.ai/). vLLM is built for GPUs; without one, use a small model on CPU (for example via llama.cpp or Ollama) or rent a GPU by the hour for the benchmark |
| Network refresher | [Stanford CS144](https://cs144.stanford.edu/): use only the lecture notes on transport and reliability, and DNS. The labs are a heavy C++ build (about 100 hours); skip them |
| Distributed systems | [MIT 6.5840 schedule and notes](https://pdos.csail.mit.edu/6.824/schedule.html): RPC and threads, GFS, Paxos, Raft |

## Schedule (about 10-12 h/week, Dec 1 to Jan 10), then the Zoomcamp
| Week | Focus | Work | Output |
|---|---|---|---|
| 1 (Dec 1-6) | Architecture + AI start | [System Design Primer](https://github.com/donnemartin/system-design-primer); Ousterhout talk; [Anthropic Academy](https://anthropic.skilljar.com/): Building with the Claude API (done), then AI Fluency: Framework & Foundations | One-page Ava design doc plus 2 ADRs (warehouse choice, orchestration choice); Anthropic certificates |
| 2 (Dec 7-13) | Data foundations + network refresher | [CMU 15-445](https://15445.courses.cs.cmu.edu/) lectures on storage, indexes, query execution; `EXPLAIN ANALYZE` on 3 slow queries in your own Postgres; build the incremental, idempotent ingest (watermark + upsert) in Python with [pytest](https://docs.pytest.org/) tests. [CS144](https://cs144.stanford.edu/) notes on TCP reliability and DNS (about 2 h) | Ingest with tests covering re-runs and backfills; one page of TCP/DNS notes |
| 3 (Dec 14-20) | Warehouse, transforms, containers, tracing | Load to [DuckDB](https://duckdb.org/docs/); [dbt](https://docs.getdbt.com/) staging and marts (failure rate, retry rate, latency percentiles, cost per workflow); dbt tests and freshness checks; run the pipeline as a [Docker Compose](https://docs.docker.com/compose/) stack; add [OpenTelemetry](https://opentelemetry.io/docs/languages/python/) tracing to the ingest. Skim Zoomcamp modules 1-4 as prep | Working warehouse with passing tests; `docker compose up` runs the pipeline; traces visible for each ingest run |
| 4 (Dec 21-27) | AI engineering | [HF Agents course](https://huggingface.co/learn/agents-course) Unit 1 quiz (fundamentals certificate) and final challenge; [DeepLearning.AI "Evaluating AI Agents"](https://www.deeplearning.ai/short-courses/); label 30-50 failed Ava runs as an eval set | HF certificate; eval set |
| 5 (Dec 28-Jan 3) | Distributed systems, Kubernetes, serving | [6.5840 notes](https://pdos.csail.mit.edu/6.824/schedule.html): RPC and threads, GFS, Paxos, Raft; add retries, idempotency, alerts and orchestration ([Prefect](https://docs.prefect.io/) or [Dagster](https://docs.dagster.io/)); [LFS158](https://www.credly.com/org/the-linux-foundation/badge/lfs158-introduction-to-kubernetes) (final exam for the badge); serve a small open model (Ollama on the Mac, since vLLM needs a GPU; decision D13) and benchmark latency, throughput and cost per request | Orchestrated pipeline with failure alerts; LFS158 badge; benchmark table; short write-up on failure modes (timeouts, retries, partial failure) |
| 6 (Jan 4-10) | Ship and enrol | LLM failure classifier measured against the eval set (accuracy, cost, latency); dashboard with a cost and latency panel; README with architecture diagram and a tracing screenshot; fresh-clone test; publish to GitHub; register for the [Zoomcamp](https://github.com/DataTalksClub/data-engineering-zoomcamp) cohort | Public repo, design doc, dashboard screenshots |
| Jan-Apr | Data Engineering Zoomcamp cohort | Follow homework deadlines; submit the Ava pipeline as the capstone and peer-review others | Zoomcamp certificate |

If time is short, keep this order of priority:
1. design doc;
2. working pipeline;
3. eval-measured AI layer;
4. containers and tracing;
5. serving benchmark;
6. certificates and badges.

Weeks 3 and 5 are the heaviest. If you slip, drop the model-serving benchmark and the LFS158 badge first.

## Ava pipeline: what you build
| Stage | What you build |
|---|---|
| Ingest | Incremental, idempotent extract from Postgres (watermark + upsert), so re-runs and backfills never duplicate rows |
| Warehouse | DuckDB (free, local) or BigQuery |
| Transform | dbt: raw to staging to marts (runs per agent, failure and retry rate, latency percentiles, cost per workflow) |
| Quality | dbt tests plus freshness and row-count checks per load |
| Orchestrate | Scheduled workflow with retries and failure alerts |
| Serve | Dashboard: which workflows fail most, and what they cost |
| AI layer | LLM-based failure analysis (cluster or classify failed runs), judged against a small labelled eval set |

**Deliverables:**
- a public GitHub repo with a README (architecture diagram, how to run it);
- a one-page design doc;
- dashboard screenshots.

**Success check:** someone else can clone it and reproduce the dashboard from sample data. If Ava's data is too sensitive to publish, generate a synthetic event log with the same schema.

## Paid options (not needed; skip if budget is tight)
- **Coursera, DeepLearning.AI Data Engineering Professional Certificate:** https://www.coursera.org/professional-certificates/data-engineering
  - It overlaps with the free Zoomcamp.
  - Coursera Plus is listed at about $59/month or $399/year at standard pricing; local pricing applies outside the US.
- **Udemy:** pay-per-course, usually $10-20 on sale, but it issues non-accredited completion certificates only. Not worth buying for the credential.

## Optional: Python basics certificate (freeCodeCamp)
Low value for these roles. Do it only if you still want the badge after Jan 10, or as filler on low-energy days.
- **Certification:** https://www.freecodecamp.org/learn/python-v9/
- **Quizzes:** take the module quizzes cold on the site, then drill only the misses from the cheat sheet.
- **Projects:** submit the 5 certification projects.
  - Drafts exist for 1-5.
  - 3-5 were never run against the site's tests.
  - The Budget App deposit bug is still open.
- **Exam:** 50 questions in the exam app, closed book, one attempt per week. The time limit and passing score are unpublished.
- **Rules and announcement:** https://www.freecodecamp.org/news/freecodecamps-new-python-certification-is-now-live/

## Open items
- Confirm the Data Engineering Zoomcamp 2027 start date and register.
- Take AI Fluency: Framework & Foundations next; then decide whether to add the MCP course.
- Check free-access terms for DeepLearning.AI "Evaluating AI Agents".
- Decide DuckDB vs BigQuery and the orchestration tool in Week 1, and record each as an ADR. The trade-offs are written up in the chat history and in `ava_design_doc.md`.
- Decide real Ava data vs a synthetic event log for the public repo.
- Decide where the model-serving benchmark runs (local CPU with a small model, or a rented GPU).
