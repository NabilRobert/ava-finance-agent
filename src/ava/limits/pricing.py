"""The written price list that costs come from (N1, D15).

Ava answers with gpt-5.4-mini and embeds with text-embedding-3-small, both
through SumoPod, under a hard spending cap enforced from these prices.
SumoPod's API doesn't publish prices. Its table priced gpt-5-mini, the model
before (screenshot of 2026-10-23, juku-agents d939c4f), at exactly OpenAI's
list price, so gpt-5.4-mini ($0.75 in, $4.50 out per million tokens) and
text-embedding-3-small ($0.02) are priced at OpenAI's list price too, until
SumoPod's own table is checked. SumoPod stopped offering gpt-5-mini on
2026-12-14. The local models used by the benchmark cost nothing.
"""

ANSWER_MODEL = "gpt-5.4-mini"
EMBEDDING_MODEL = "text-embedding-3-small"
LOCAL_ANSWER_MODEL = "qwen3.5:4b"  # the benchmark's comparison (D15)
LOCAL_EMBEDDING_MODEL = "bge-m3"

# Micro-dollars per token, i.e. dollars per million tokens.
MICROUSD_PER_INPUT_TOKEN = {
    ANSWER_MODEL: 0.75,
    EMBEDDING_MODEL: 0.02,
    LOCAL_ANSWER_MODEL: 0.0,
    LOCAL_EMBEDDING_MODEL: 0.0,
}
MICROUSD_PER_OUTPUT_TOKEN = {
    ANSWER_MODEL: 4.50,
    EMBEDDING_MODEL: 0.0,
    LOCAL_ANSWER_MODEL: 0.0,
    LOCAL_EMBEDDING_MODEL: 0.0,
}

# Embedding calls are costed from their text, since Ollama reports no usage.
ESTIMATED_TOKENS_PER_WORD = 1.3


def estimate_tokens(text: str) -> int:
    return round(len(text.split()) * ESTIMATED_TOKENS_PER_WORD)


def estimate_cost_microusd(model: str | None, input_tokens: int, output_tokens: int) -> int:
    """Estimated cost in whole micro-dollars; steps without a model cost nothing."""
    if model is None:
        return 0
    cost = (
        input_tokens * MICROUSD_PER_INPUT_TOKEN[model]
        + output_tokens * MICROUSD_PER_OUTPUT_TOKEN[model]
    )
    return round(cost)
