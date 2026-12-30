"""Deleting data, and keeping it deleted (A8, D38 rules 7 to 9, D91).

- `owners.py`: deleting an owner after a grace period; `rows.py`: the rows that removes.
- `restore_list.py`: the list of deleted owners that survives a restore.
- `retention.py`: the purge job; `unconnected.py`: email sign-ups that never connected a chat.
- `blocked_list.py`: a blocked account can't sign up again once deleted.
- `unpaid_job.py`: accounts frozen for not paying for 30 days (D160); `unpaid_alerts.py`: what
  the admin hears of them; `day_counts.py`: the numbers both daily caps count;
  `start_day.py`: a changed start day deletes nobody.
- `one_run.py`: one run of the deletions at a time.
- `owner_jobs.py`: the daily jobs that run them with the owner's login.

Deleting only someone's holdings is `ava.holdings.deletion`.
"""
