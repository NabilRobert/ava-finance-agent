---
title: Reliability
---

```sql by_kind
select kind, sum(requests) as requests, sum(failed) as failed,
    sum(failed)::double / nullif(sum(requests - refused), 0) as failure_rate
from marts.failure_rate
group by kind
order by failure_rate desc
```

```sql refusals
select day, refusal_reason, refusals from marts.refusals order by day
```

```sql retries
select step_kind, sum(retried) as retried, sum(rescued) as rescued,
    sum(rescued)::double / nullif(sum(retried), 0) as rescue_rate
from marts.retries
group by step_kind
having sum(retried) > 0
order by retried desc
```

```sql prices
select day, price_group, fresh_share, fetches_tried, worked_share, backup_share
from marts.price_freshness
order by day desc, price_group
```

```sql labels
select rule_label, count(*) as failures from marts.failure_labels group by rule_label order by failures desc
```

## Which kind of request fails most?

<DataTable data={by_kind}>
  <Column id=kind />
  <Column id=requests />
  <Column id=failed />
  <Column id=failure_rate fmt=pct1 />
</DataTable>

## Why are requests refused?

Refused requests never ran: a gate stopped them (a missing key, an unknown
person, someone waiting for approval, the spending cap).

<BarChart data={refusals} x=day y=refusals series=refusal_reason title="Refusals by day and reason" />

## Do retries help?

<DataTable data={retries}>
  <Column id=step_kind />
  <Column id=retried />
  <Column id=rescued />
  <Column id=rescue_rate fmt=pct0 />
</DataTable>

## Are prices fresh?

Prices are fetched every 6 hours, from a backup source when the main one fails
(D53). The share of each day the latest price was at most 6 hours old, and how
the fetches went. Today's row covers the hours so far.

<DataTable data={prices}>
  <Column id=day />
  <Column id=price_group />
  <Column id=fresh_share fmt=pct1 />
  <Column id=fetches_tried />
  <Column id=worked_share fmt=pct0 />
  <Column id=backup_share fmt=pct0 />
</DataTable>

## Why do runs fail?

The rule baseline's label for each failure, from its error type. The
classifier's labels join here once it beats this baseline (P8).

<BarChart data={labels} x=rule_label y=failures swapXY=true />
