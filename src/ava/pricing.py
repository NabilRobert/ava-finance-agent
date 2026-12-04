"""The written price list that costs come from (N1, D15).

Ava answers with gpt-5-mini through SumoPod, under a hard spending cap, and
the cap is enforced from these prices. Until SumoPod's own rates are added,
the answer model uses OpenAI's list price (2026-12-04). The local models
used by the benchmark cost nothing.
"""

ANSWER_MODEL = "gpt-5-mini"
EMBEDDING_MODEL = "bge-m3"
LOCAL_ANSWER_MODEL = "qwen3.5:4b"  # the benchmark's comparison (D15)

# Micro-dollars per token, i.e. dollars per million tokens.
MICROUSD_PER_INPUT_TOKEN = {ANSWER_MODEL: 0.25, EMBEDDING_MODEL: 0.0, LOCAL_ANSWER_MODEL: 0.0}
MICROUSD_PER_OUTPUT_TOKEN = {ANSWER_MODEL: 2.00, EMBEDDING_MODEL: 0.0, LOCAL_ANSWER_MODEL: 0.0}


def estimate_cost_microusd(model: str | None, input_tokens: int, output_tokens: int) -> int:
    """Estimated cost in whole micro-dollars; steps without a model cost nothing."""
    if model is None:
        return 0
    cost = (
        input_tokens * MICROUSD_PER_INPUT_TOKEN[model]
        + output_tokens * MICROUSD_PER_OUTPUT_TOKEN[model]
    )
    return round(cost)
