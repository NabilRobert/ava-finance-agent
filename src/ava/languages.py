"""Which languages Yosan answers in (D41): English, Indonesian and Japanese.

`ask/answer.py: prepare` checks a question here, after the gates and before the cache or the
model. A question in another language is refused as `unsupported_language`, so it costs
no tokens. The check leans hard towards letting people in: a short, numeric or mixed
message ("kopi 35rb", "berapa?") always passes, and a question is refused only when the
detector gives the three languages almost no chance at all.

The detector is lingua (Apache-2.0), built with only the languages it must tell apart:
the three, plus the common languages a question might come in instead. Without those
others it could only ever choose among the three, and nothing would be refused.
"""

from functools import cache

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
    if letters_in(text) < MIN_LETTERS_TO_JUDGE:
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
    if sum(char.isalpha() for char in text) < MIN_LETTERS_TO_JUDGE:
        return "ja" if _has_kana(text) else None
    language = _detector().detect_language_of(text)
    if language is None:
        return None
    return MESSAGE_LANGUAGE.get(language)


def message_language(text: str) -> str:
    """Which of Yosan's languages a text is in; English when unsure."""
    return detected_language(text) or DEFAULT_MESSAGE_LANGUAGE
