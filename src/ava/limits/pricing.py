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
# Only Latin script is near OpenAI's four characters a token. Japanese and Chinese are
# written without spaces, about one token a character (bug hunt 114 re-check), and Thai,
# Arabic, Cyrillic, Devanagari and the rest come to one to three characters a token; an
# emoji is a token or more. Counted as Latin words they came to a third or less of their
# tokens (bug 127), which let long text slip past the memory budget and the costs. So every
# character outside Latin script (Basic Latin, Latin-1, Latin Extended-A and -B, and
# Latin Extended Additional, for Vietnamese) counts as one token of its own, erring high.
# A small rule over a tokenizer: tiktoken would fetch its vocabulary from the internet on
# first use, and SumoPod doesn't say which tokenizer its model uses.
NON_LATIN_CHARACTER = re.compile(r"[^\s\u0000-\u024f\u1e00-\u1eff]")
# A long run with no spaces (a URL, "aaaa…", a pasted key) is one "word": 2,000 "a"s
# in a row counted as one token (bug hunt 117). OpenAI's rule of thumb is about four characters
# a token in English, so Latin text counts as the larger of its words times 1.3 and its
# characters over 4. Long words, as in Indonesian, count a little
# more than before: erring high keeps memory and costs inside their caps.
CHARACTERS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    non_latin_characters = len(NON_LATIN_CHARACTER.findall(text))
    latin_text = NON_LATIN_CHARACTER.sub("", text)
    words = NON_LATIN_CHARACTER.sub(" ", text).split()
    by_words = round(len(words) * ESTIMATED_TOKENS_PER_WORD)
    by_characters = round(len(latin_text) / CHARACTERS_PER_TOKEN)
    return max(by_words, by_characters) + non_latin_characters


def estimate_cost_microusd(model: str | None, input_tokens: int, output_tokens: int) -> int:
    """Estimated cost in whole micro-dollars; steps without a model cost nothing."""
    if model is None:
        return 0
    cost = (
        input_tokens * MICROUSD_PER_INPUT_TOKEN[model]
        + output_tokens * MICROUSD_PER_OUTPUT_TOKEN[model]
    )
    return round(cost)
