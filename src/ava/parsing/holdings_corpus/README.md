# The holdings corpus

Hand-written messages about holdings (Yosan v2, D55), with the reading a careful
reader would give. None comes from a real person.

- `dev.jsonl`: the rules in `src/ava/parsing/holdings.py` are written against this set,
  and every message in it must read as labelled.
- `holdout.jsonl`: never tuned on; it only scores the rules
  (`tests/ava/parsing/test_holdings_corpus.py`, bar: 90%).

Both sets were written by the same author as the rules, before the rules existed. So the
holdout isn't unseen in the strict sense, and its score runs high. A fair measure needs
fresh messages written by someone else; add them to `holdout.jsonl`.

## One line, one message

```json
{"text": "emas 10 gram", "outcome": "holding", "side": "owned", "kind": "gold", "unit": "XAU", "amount": 10000}
{"text": "beli emas 2jt", "outcome": "ask_kind"}
{"text": "makan 25rb", "outcome": "not_holding"}
```

- `outcome`: `holding`, `ask_kind` (could be spending: the person picks), or
  `not_holding` (an entry, a question, a greeting).
- `amount` is in minor units: milligrams for gold (`XAU`) and silver (`XAG`), cents for
  dollars, whole rupiah and yen. `null` means the draft asks for it.
- `kind` is `null` when no word gives it: the person picks it from buttons.
- The reader's home currency is rupiah. An optional `note` says why a label isn't obvious.
