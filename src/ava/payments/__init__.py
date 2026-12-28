"""Paying for a plan by bank transfer (D132 to D134): a person signs up, sends a proof, the
admin approves it, and a code, or its day coming, switches the plan on.

- `requests.py`: signing up and cancelling, one open request per person.
- `proofs.py`, `proof_files.py`: the photo or PDF of the transfer, sealed, and its removal.
- `decisions.py`: the admin's Setujui, Tolak, Batalkan and Dikembalikan.
- `activation.py`, `periods.py`: the code, the automatic start, and the paid days.
- `admin_list.py`: the admin's list; `admin_filters.py`: what narrows it.
- `choices.py`: the lengths sold. `own_payments.py`: what a person paid for before.
- `payer_names.py`: who made a request, for the admin. `proof_alert.py`: telling them of a proof.
- `income.py`: what came in. `kept_payments.py`: what stays of it after a deletion.
- `bank.py`: the account people pay to.
"""
