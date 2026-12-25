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

import re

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

# Embedding calls are costed from their text, since Ollama reports no usage, and D37's
# memory budget is measured with the same estimate.
ESTIMATED_TOKENS_PER_WORD = 1.3
# Japanese and Chinese are written without spaces, about one token a character, so each
# character counts on its own: as one "word", a 2,000-character question let a hundred of
# them into the 4,000-token memory (bug hunt 114 re-check). Kana, CJK ideographs, hangul
# and half-width katakana.
WIDE_CHARACTER = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uff66-\uff9f]")
# A long run with no spaces (a URL, "aaaa…", a pasted key) is one "word": 2,000 "a"s
# in a row counted as one token (bug hunt 117). OpenAI's rule of thumb is about four characters
# a token in English, so text other than the wide characters counts as the larger of its
# words times 1.3 and its characters over 4. Long words, as in Indonesian, count a little
# more than before: erring high keeps memory and costs inside their caps.
CHARACTERS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    wide_characters = len(WIDE_CHARACTER.findall(text))
    narrow_text = WIDE_CHARACTER.sub("", text)
    by_words = round(len(WIDE_CHARACTER.sub(" ", text).split()) * ESTIMATED_TOKENS_PER_WORD)
    by_characters = round(len(narrow_text) / CHARACTERS_PER_TOKEN)
    return max(by_words, by_characters) + wide_characters


def estimate_cost_microusd(model: str | None, input_tokens: int, output_tokens: int) -> int:
    """Estimated cost in whole micro-dollars; steps without a model cost nothing."""
    if model is None:
        return 0
    cost = (
        input_tokens * MICROUSD_PER_INPUT_TOKEN[model]
        + output_tokens * MICROUSD_PER_OUTPUT_TOKEN[model]
    )
    return round(cost)
