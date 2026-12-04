"""The failure classifier (P8): why a failed run failed, read from metadata only.

It must earn its place: on Arthur's labelled runs it has to beat the rule
baseline (error type → label, transform/seeds/rule_labels.csv) by at least 10
points of macro-F1, or the rule ships instead (phase 3).

- runs.py: a failed run as the classifier sees it (kind, context, steps; never
  the question or the answer), from the warehouse or the benchmark's file;
- labels.py: the label set, the rule baseline and Arthur's labels from Label Studio;
- model.py: the LLM classifier (PydanticAI), under its own spending cap;
- evaluate.py: per-label F1, macro-F1 and the verdict.
"""
