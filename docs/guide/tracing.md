# The flow of a trace: watching Yosan and the bot

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Yosan's API, the web back end and the bot send spans to agent-observability's viewer
when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (D26); the pipeline reads them back.

```mermaid
flowchart LR
    update["src/bot/telemetry.py: UpdateTracing<br/>(bot update span)"] -- traceparent --> request["src/ava/telemetry.py: TracingMiddleware<br/>(POST /v1/questions span)"]
    beats["src/ava/telemetry.py: heartbeat<br/>(every 15 minutes)"] --> viewer[("agent-observability's viewer")]
    update --> viewer
    request --> viewer
    viewer -- "Jaeger v3 API" --> watch["orchestration/watch.py<br/>(sensor, every 5 minutes)"]
    watch --> telegram["alerts.py: the admin only"]
```

1. **Each service sets up tracing once** with `src/ava/telemetry.py: configure_tracing`
   and its own name (`ava`, `ava-bot`, `ava-web`, `ava-whatsapp`, `ava-pipeline`): in
   `src/ava/cli.py: serve`, `src/bot/app.py: run`, `src/web/app.py: run`,
   `src/whatsapp/app.py` and the pipeline's CLI. Each shuts the
   provider down on the way out, so the last spans are sent.
2. **A bot update** becomes a `bot update` span (`src/bot/telemetry.py: UpdateTracing`)
   with its kind and whether a handler took it (`src/bot/app.py: build_dispatcher` adds
   it). The bot's and the web's httpx clients send the trace to Yosan
   (`src/ava/telemetry.py: inject_trace_context`), so Yosan's request span joins it.
3. **An HTTP request** to Yosan or the web back end becomes one span named by its route
   template (`TracingMiddleware`, added by `instrument_app` in `src/ava/api/app.py: create_app`
   and `src/web/app.py: create_web_app`); a 5xx marks it as an error. Both apps turn
   FastAPI's own tracing off, since it records paths with ids in them.
4. **A heartbeat** span every 15 minutes says the service is up and its check passed
   (`heartbeat`, with `database_check` for Yosan, `TelegramHeartbeat` for the bot, and
   `src/web/app.py: ava_answers` for the web back end, which is healthy while Yosan answers).
   Each app's lifespan runs it.
5. **The watcher** (`orchestration/watch.py: find_problems`) reads each service's last
   45 minutes: no beat in that time is "down", 5 or more failed spans in the last 15
   minutes an error spike, and every service silent at once a viewer problem; `alert_changes` sends the admin new problems, repeats open ones every
   4 hours, and says when one is solved.
