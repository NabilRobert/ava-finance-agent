---
title: Cost
---

Estimated from tokens and a written price list (`src/ava/limits/pricing.py`); the
real spend is capped at $3 in Ava's code.

```sql by_step
select step_kind, model, sum(estimated_cost_usd) as estimated_cost_usd, sum(requests) as requests
from marts.cost
group by step_kind, model
order by estimated_cost_usd desc
```

```sql daily_cost
select day, sum(estimated_cost_usd) as estimated_cost_usd from marts.cost group by day order by day
```

```sql cache
select day, hit_rate, estimated_saved_usd from marts.cache order by day
```

## Which step costs most?

<DataTable data={by_step}>
  <Column id=step_kind />
  <Column id=model />
  <Column id=requests />
  <Column id=estimated_cost_usd fmt=usd4 />
</DataTable>

<BarChart data={daily_cost} x=day y=estimated_cost_usd yFmt=usd2 title="Estimated cost by day" />

## Does the answer cache pay?

<LineChart data={cache} x=day y=hit_rate yFmt=pct0 title="Cache hit rate" />
