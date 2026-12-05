---
title: Ava, every morning
---

What happened to Ava's requests, from metadata only: never a question, an
answer, an amount or a name. Each chart answers one of the morning questions
(docs/planning/phase-3-measurement-plan.md); each table comes from one mart
in `transform/models/marts/`.

```sql daily
select
    day,
    sum(requests) as requests,
    sum(failed) as failed,
    sum(failed)::double / nullif(sum(requests - refused), 0) as failure_rate
from marts.failure_rate
group by day
order by day
```

```sql headline
select
    sum(requests) as requests,
    sum(failed)::double / nullif(sum(requests - refused), 0) as failure_rate
from marts.failure_rate
```

```sql cost_total
select sum(estimated_cost_usd) as estimated_cost_usd from marts.cost
```

<BigValue data={headline} value=requests fmt=num0 title="Requests" />
<BigValue data={headline} value=failure_rate fmt=pct1 title="Failure rate (of requests that ran)" />
<BigValue data={cost_total} value=estimated_cost_usd fmt=usd2 title="Estimated model cost" />

## Is Ava failing more?

<LineChart data={daily} x=day y=failure_rate yFmt=pct1 title="Failure rate by day" />

<BarChart data={daily} x=day y=requests title="Requests by day" />

The rest, one page each: [reliability](/reliability), [speed](/speed),
[cost](/cost), [answers](/answers).
