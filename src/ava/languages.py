"""Which languages Yosan answers in (D41): English, Indonesian and Japanese.

`ask/answer.py: prepare` checks a question here, after the gates and before the cache or the
model. A question in another language is refused as `unsupported_language`, so it costs
no tokens. The check leans hard towards letting people in: a short, numeric or mixed
message ("kopi 35rb", "berapa?") always passes, and a question is refused only when the
detector gives the three languages almost no chance at all.

The detector is lingua (Apache-2.0), built with only the languages it must tell apart:
the three, plus the common languages a question might come in instead. Without those
others it could only ever choose among the three, and nothing would be refused.

A slip or two in a question's words could tip lingua to another language ("brp kpoi bulan ini"
read as Tagalog, "top 3 epxenses this month" refused), so Yosan's own everyday words
(ava/language_words/) are asked first, and lingua decides only when they don't tell (bug 214).
"""

import re
from functools import cache
from importlib.resources import files

from lingua import Language, LanguageDetector, LanguageDetectorBuilder

# Malay counts as Indonesian: lingua reads much everyday Indonesian as Malay
# ("pengeluaran terbesar bulan lalu apa ya" scores 0.59 Malay, 0.41 Indonesian).
ANSWER_LANGUAGES = frozenset(
    {Language.ENGLISH, Language.INDONESIAN, Language.MALAY, Language.JAPANESE}
)
OTHER_LANGUAGES = (
    Language.ARABIC,
    Language.CHINESE,
    Language.DUTCH,
    Language.FRENCH,
    Language.GERMAN,
    Language.HINDI,
    Language.ITALIAN,
    Language.KOREAN,
    Language.PORTUGUESE,
    Language.RUSSIAN,
    Language.SPANISH,
    Language.TAGALOG,
    Language.THAI,
    Language.TURKISH,
    Language.VIETNAMESE,
)
# Fewer letters than this (words with digits not counted) is too little to judge, so it
# passes: "berapa?", "makasih ya", "ramen 1200円". Measured: lingua's guesses on messages this
# short are close to noise ("hi" comes out Vietnamese).
MIN_LETTERS_TO_JUDGE = 10
# The three languages' summed confidence below which a question is refused. On the test set
# in tests/ava/test_languages.py, supported questions of 10+ letters scored at least 0.38 and
# foreign ones at most 0.03; 0.1 sits between them, nearer the foreign side.
SUPPORTED_FLOOR = 0.1


KNOWN_WORDS = files("ava.language_words")
KNOWN_WORD_LANGUAGES = ("en", "id")
# One known word alone ("ini", "the") could sit in a sentence of any language; two of one
# language, and more than of the other, tell it.
MIN_KNOWN_WORDS = 2
NOTE_MARK = "#"
# A word is letters, with one apostrophe inside ("what's"; \u2019 is the curly one phones
# type); digits and marks split words.
WORD_PATTERN = re.compile(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)?")


def _read_known_words(code: str) -> frozenset[str]:
    lines = KNOWN_WORDS.joinpath(f"{code}.txt").read_text().splitlines()
    return frozenset(
        line.strip().casefold() for line in lines if line.strip() and not line.startswith(NOTE_MARK)
    )


@cache
def _known_words() -> dict[str, frozenset[str]]:
    by_language = {code: _read_known_words(code) for code in KNOWN_WORD_LANGUAGES}
    shared = by_language["en"] & by_language["id"]
    if shared:
        raise ValueError(
            f"ava/language_words: {sorted(shared)} sit in more than one list; keep each in one"
        )
    return by_language


def known_word_language(text: str) -> str | None:
    """The language of a text's everyday words, as "en" or "id": at least MIN_KNOWN_WORDS of
    one, and more than of the other. None when the words don't tell."""
    words = WORD_PATTERN.findall(text.casefold())
    counts = {code: sum(word in known for word in words) for code, known in _known_words().items()}
    best = max(counts, key=counts.__getitem__)
    is_ahead = all(count < counts[best] for code, count in counts.items() if code != best)
    return best if counts[best] >= MIN_KNOWN_WORDS and is_ahead else None


@cache
def _detector() -> LanguageDetector:
    """Built on first use; its models load lazily, about 25 MB (D41)."""
    return LanguageDetectorBuilder.from_languages(*ANSWER_LANGUAGES, *OTHER_LANGUAGES).build()


def letters_in(text: str) -> int:
    """Letters in the words that have no digits: "kopi 35rb" has 4."""
    words = [word for word in text.split() if not any(char.isdigit() for char in word)]
    return sum(char.isalpha() for char in "".join(words))


def is_answer_language(text: str) -> bool:
    """True unless the question is clearly in a language Yosan doesn't answer in."""
    if letters_in(text) < MIN_LETTERS_TO_JUDGE or known_word_language(text) is not None:
        return True
    confidences = _detector().compute_language_confidence_values(text)
    supported = sum(
        confidence.value for confidence in confidences if confidence.language in ANSWER_LANGUAGES
    )
    return supported >= SUPPORTED_FLOOR


# Which of Yosan's messages a text gets: Malay reads as Indonesian, as it does at the gate.
MESSAGE_LANGUAGE = {
    Language.ENGLISH: "en",
    Language.INDONESIAN: "id",
    Language.MALAY: "id",
    Language.JAPANESE: "ja",
}
DEFAULT_MESSAGE_LANGUAGE = "en"
MESSAGE_LANGUAGE_CODES = frozenset(MESSAGE_LANGUAGE.values())


# Hiragana and katakana: even "資産は？" is plainly Japanese, though far under
# MIN_LETTERS_TO_JUDGE. Kanji alone isn't: "我的资产？" is Chinese written in the same
# characters, so a short question with no kana is left to the person's saved language.
KANA_RANGE = ("぀", "ヿ")


def _has_kana(text: str) -> bool:
    low, high = KANA_RANGE
    return any(low <= char <= high for char in text)


def detected_language(text: str) -> str | None:
    """Which of Yosan's languages a text is in, as "en", "id" or "ja"; None when unsure.
    Every letter counts here, unlike at the gate: Japanese has no spaces, so a sentence with
    "5万" in it would be one word with a digit, and no letters at all."""
    by_words = known_word_language(text)
    if by_words is not None:
        return by_words
    if sum(char.isalpha() for char in text) < MIN_LETTERS_TO_JUDGE:
        return "ja" if _has_kana(text) else None
    language = _detector().detect_language_of(text)
    if language is None:
        return None
    return MESSAGE_LANGUAGE.get(language)


def message_language(text: str) -> str:
    """Which of Yosan's languages a text is in; English when unsure."""
    return detected_language(text) or DEFAULT_MESSAGE_LANGUAGE
