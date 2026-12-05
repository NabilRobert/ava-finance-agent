---
title: Speed
---

Percentiles are worked out from request rows, never by averaging other
percentiles (`mart_latency`).

```sql latency
select hour, kind, requests, p50_ms / 1000 as p50_seconds, p95_ms / 1000 as p95_seconds
from marts.latency
order by hour
```

```sql asks
select hour, p95_seconds from ${latency} where kind = 'ask'
```

<LineChart data={asks} x=hour y=p95_seconds title="Questions: p95 seconds by hour" />

<LineChart data={latency} x=hour y=requests series=kind title="Requests by hour (the 10x hour stands out)" />
