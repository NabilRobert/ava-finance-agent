"""The written price list that cost estimates come from (N1).

Ava runs on a local model at $0, so every cost in the marts is an estimate:
what the same tokens would cost on a comparable hosted model. The prices
below are that assumption, stated once. Change them here and the estimates
follow; nothing is ever charged.
"""

ANSWER_MODEL = "qwen3:4b"
EMBEDDING_MODEL = "bge-m3"

# Micro-dollars per token, i.e. dollars per million tokens. Assumed hosted
# prices for a small model of the same class (2026-12-04).
MICROUSD_PER_INPUT_TOKEN = {ANSWER_MODEL: 0.15, EMBEDDING_MODEL: 0.02}
MICROUSD_PER_OUTPUT_TOKEN = {ANSWER_MODEL: 0.60, EMBEDDING_MODEL: 0.0}


def estimate_cost_microusd(model: str | None, input_tokens: int, output_tokens: int) -> int:
    """Estimated cost in whole micro-dollars; steps without a model cost nothing."""
    if model is None:
        return 0
    cost = (
        input_tokens * MICROUSD_PER_INPUT_TOKEN[model]
        + output_tokens * MICROUSD_PER_OUTPUT_TOKEN[model]
    )
    return round(cost)
