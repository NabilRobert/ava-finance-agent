---
title: Answers
---

Thumbs up and down on answers: a sanity signal, not a statistic (phase 3).

```sql thumbs
select day, context, rated_answers, thumbs_up_share from marts.accuracy order by day
```

<LineChart data={thumbs} x=day y=thumbs_up_share series=context yFmt=pct0 title="Share of answers rated up" />
