"""The starter word lists (D123): data files read into one phrase-to-category map, and the
matching that finds a listed phrase in an entry's name, in Indonesian, English and Japanese.

Every name here is made up for the test.
"""

from pathlib import Path

import pytest

from ava.parsing import category_words, starter_words
from ava.parsing.holding_words import HOLDING_KINDS, PLAIN_HOLDING_KINDS
from ava.parsing.keywords import COMMAND_WORDS, DEFAULT_SPENDING_CATEGORY, SPENDING_CATEGORIES
from ava.parsing.name_matching import fold_name, head_of, phrase_in_name
from ava.parsing.starter_words import (
    ALL_STARTER_PHRASES,
    STARTER_PHRASES,
    load_starter_phrases,
    starter_category,
)

WORDS_FOLDER = Path(category_words.__file__).parent
# Word files are data, not code, so they may run past the 300-line limit for code (D149).
MAX_LINES_PER_FILE = 600


def test_every_word_file_names_a_known_category_and_language() -> None:
    files = sorted(WORDS_FOLDER.glob("*/*.txt"))
    categories = {category.lower() for category in SPENDING_CATEGORIES}
    assert files
    for file in files:
        assert file.parent.name in starter_words.WORD_FOLDERS, file
        assert file.stem in categories, file


def test_no_word_file_passes_the_size_limit() -> None:
    for file in WORDS_FOLDER.glob("*/*.txt"):
        assert len(file.read_text("utf-8").splitlines()) <= MAX_LINES_PER_FILE, file


def test_no_phrase_is_listed_twice() -> None:
    seen: dict[str, Path] = {}
    for file in sorted(WORDS_FOLDER.glob("*/*.txt")):
        for line in file.read_text("utf-8").splitlines():
            phrase = fold_name(line.strip().removeprefix(starter_words.PLACE_MARK))
            if not phrase or phrase.startswith("#"):
                continue
            assert phrase not in seen, f"{phrase!r} is in {seen.get(phrase)} and {file}"
            seen[phrase] = file


def test_a_phrase_under_two_categories_stops_loading(monkeypatch: pytest.MonkeyPatch) -> None:
    class _File:
        def __init__(self, text: str) -> None:
            self.text = text

        def read_text(self, _encoding: str) -> str:
            return self.text

    files = [("Makan", _File("kopi\n")), ("Hiburan", _File("kopi\n"))]
    monkeypatch.setattr(starter_words, "_category_files", lambda: files)
    with pytest.raises(ValueError, match="'kopi' is listed under both Makan and Hiburan"):
        load_starter_phrases()


def test_the_lists_hold_no_command_word() -> None:
    assert COMMAND_WORDS.isdisjoint(STARTER_PHRASES)


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("nasi goreng", "Makan"),
        ("grab bike ke kantor", "Transport"),
        ("water bill", "Tagihan"),
        ("cough medicine", "Kesehatan"),
        ("zakat fitrah", DEFAULT_SPENDING_CATEGORY),
        ("ラーメン", "Makan"),
        ("家賃", "Tagihan"),
    ],
)
def test_a_listed_phrase_places_the_name(name: str, category: str) -> None:
    assert starter_category(name) == category


def test_a_name_with_no_listed_phrase_is_not_placed() -> None:
    assert starter_category("avengers doomsday") is None


def test_lainnya_is_placed_by_its_own_words_not_by_default() -> None:
    assert starter_category("potong rambut") == DEFAULT_SPENDING_CATEGORY


def test_a_word_that_means_two_things_is_left_out() -> None:
    assert starter_category("gas") is None
    assert starter_category("gas elpiji") == "Belanja"


def test_the_longest_phrase_wins() -> None:
    assert starter_category("sabun cuci mobil") == "Belanja"  # "sabun cuci" over "mobil"
    assert starter_category("tol tiket konser") == "Hiburan"  # not "tol", though it's first
    assert starter_category("コンビニ弁当") == "Makan"


def test_of_two_phrases_as_long_the_first_in_the_name_wins() -> None:
    assert starter_category("teh tol") == "Makan"
    assert starter_category("tol teh") == "Transport"


def test_latin_phrases_match_whole_words_only() -> None:
    assert starter_category("kosmetik") == "Belanja"  # not "kos", a room's rent
    assert phrase_in_name("kosmetik", frozenset({"kos"})) is None


def test_digits_may_touch_a_word() -> None:
    assert starter_category("pertamax92") == "Transport"


def test_a_plural_finds_its_listed_word() -> None:
    assert starter_category("painkillers") == "Kesehatan"
    assert starter_category("lunches") == "Makan"


def test_a_two_letter_word_is_found_too() -> None:
    assert starter_category("rs siloam") == "Kesehatan"


# The last is LUNCH in full-width letters.
@pytest.mark.parametrize("name", ["ランチ", "らんち", "ﾗﾝﾁ", "\uff2c\uff35\uff2e\uff23\uff28"])
def test_widths_case_and_hiragana_are_read_alike(name: str) -> None:
    assert starter_category(name) == "Makan"


def test_japanese_is_found_inside_a_longer_name() -> None:
    assert starter_category("会社の近くでラーメン大盛り") == "Makan"


def test_the_thing_before_a_place_word_decides() -> None:
    assert starter_category("taksi ke rumah sakit") == "Transport"
    assert starter_category("coffee at the gas station") == "Makan"


def test_the_thing_after_japanese_no_decides() -> None:
    assert starter_category("映画館のポップコーン") == "Makan"
    assert starter_category("ガソリンスタンドのコーヒー") == "Makan"  # the shorter phrase
    assert starter_category("病院の駐車場") == "Transport"


def test_an_english_name_says_the_thing_last() -> None:
    assert starter_category("airport sandwich") == "Makan"
    assert starter_category("coffee mug") == "Belanja"
    assert starter_category("movie popcorn") == "Makan"


def test_an_indonesian_name_says_the_thing_first() -> None:
    assert starter_category("sabun mobil") == "Belanja"  # car soap, not the car


def test_a_word_with_another_meaning_at_the_end_is_tied_to_a_phrase() -> None:
    assert starter_category("beer glasses") == "Belanja"  # not spectacles
    assert starter_category("bp monitor") == "Kesehatan"  # not a screen
    assert starter_category("cable tv") == "Tagihan"


def test_a_brand_first_is_still_the_thing() -> None:
    assert starter_category("chatime brown sugar") == "Makan"


def test_the_thing_before_a_time_word_decides() -> None:
    assert starter_category("taxi home after drinks") == "Transport"
    assert starter_category("gojek habis kondangan") == "Transport"


def test_a_word_with_two_meanings_alone_is_left_to_the_model() -> None:
    assert starter_category("sewa tenda") is None  # a rental, not the rent
    assert starter_category("periksa mobil") == "Transport"  # a car check, not a doctor's


def test_the_whole_name_decides_when_its_head_names_nothing() -> None:
    assert starter_category("gas for the scooter") == "Transport"


def test_a_name_starting_with_a_place_word_has_no_head() -> None:
    assert head_of("di indomaret") is None
    assert head_of("のり弁") is None


def test_japanese_no_after_hiragana_still_splits_off_the_thing() -> None:
    assert head_of("映画館までのバス") == fold_name("バス")
    assert starter_category("温泉行きの特急") == "Transport"


def test_japanese_no_before_hiragana_keeps_the_name_whole() -> None:
    assert head_of("犬のおやつ") is None
    assert starter_category("犬のおやつ") == "Belanja"


def test_a_line_starting_with_the_place_mark_lists_a_place() -> None:
    assert "bioskop" in starter_words.STARTER_PLACES
    assert STARTER_PHRASES["bioskop"] == "Hiburan"
    assert "popcorn" not in starter_words.STARTER_PLACES


def test_what_was_bought_wins_over_a_longer_place() -> None:
    assert starter_category("popcorn bioskop") == "Makan"
    assert starter_category("parkir rumah sakit") == "Transport"
    assert starter_category("cinema nachos") == "Makan"


def test_a_place_alone_names_its_category() -> None:
    assert starter_category("bioskop") == "Hiburan"
    assert starter_category("rumah sakit") == "Kesehatan"


def test_a_word_inside_a_place_is_not_what_was_bought() -> None:
    assert starter_category("train station udon") == "Makan"
    assert starter_category("まいばすけっと") == "Belanja"  # not the バス inside it


# Spending words before D123 too, so a person's own kind named like one was already hidden.
SPENDING_BEFORE_THE_LISTS = {"motor", "mobil", "cicilan"}
# Both on purpose, as "cicilan" is: an amount beside one is a payment, "sisa angsuran" a debt
# (D162). An own kind with such a name is still read (test_instalments.py).
PAYMENT_OR_DEBT = {"angsuran", "instalment", "installment"}


def test_no_new_starter_phrase_is_also_a_holding_kind_word() -> None:
    """An own kind named like a spending word is dropped by the holdings reader (K9b), so
    a phrase such as "kpr" or "kartu kredit" would stop someone's own "KPR" being read."""
    holding_words: set[str] = set()
    for _, _, words in (*HOLDING_KINDS, *PLAIN_HOLDING_KINDS):
        holding_words.update(fold_name(word) for word in words)
    clashes = holding_words & set(ALL_STARTER_PHRASES)
    assert clashes <= SPENDING_BEFORE_THE_LISTS | PAYMENT_OR_DEBT


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("school fees", "Tagihan"),
        ("cicilan hp", "Tagihan"),
        ("携帯の支払い", "Tagihan"),
        ("phone repair", "Lainnya"),
        ("jasa pindahan", "Lainnya"),
        ("年賀状", "Lainnya"),
        ("car registration", "Tagihan"),  # a yearly bill, as stnk is
        ("perpanjang sim", "Transport"),  # a driving licence here, not a SIM card
        ("定期代", "Transport"),
        ("pottery class", "Hiburan"),
        ("tooth extraction", "Kesehatan"),
        ("milkshake", "Makan"),
        ("shower gel", "Belanja"),
        ("duvet cover", "Belanja"),
        ("toys", "Belanja"),  # a three-letter word takes no plural, so both are listed
        ("gas for the car", "Transport"),  # a bare "gas" stays out: it is also a bill
        ("copay", "Kesehatan"),
    ],
)
def test_the_lists_grown_for_d149_place_everyday_names(name: str, category: str) -> None:
    assert starter_category(name) == category


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("lunch with emi", "Makan"),  # a person's name, not an instalment ("emi payment")
        ("retribusi parkir", "Transport"),  # a parking charge, though "retribusi sampah" is a bill
        ("kopi saat pindahan", "Makan"),  # only "jasa pindahan" is the moving firm
        ("ballet flats", "Belanja"),  # shoes, though "ballet" is a show
        ("blu-ray player", "Belanja"),  # the device, not the disc
        ("gaming laptop", "Belanja"),  # "gaming" is left out: it describes the thing
        ("laundry basket", "Belanja"),  # the basket, not the laundry service
        ("cling film", "Belanja"),  # kitchen wrap, not a film
        ("lunch box", "Makan"),  # a boxed meal, so left out of Belanja
    ],
)
def test_a_new_word_does_not_take_over_a_name_it_only_appears_in(name: str, category: str) -> None:
    assert starter_category(name) == category


def _phrases_in(file: Path) -> int:
    lines = file.read_text("utf-8").splitlines()
    return sum(1 for line in lines if line.strip() and not line.startswith("#"))


def test_indonesian_has_the_most_phrases_in_every_category() -> None:
    # Most people using Yosan write Indonesian, so its lists are the largest.
    for indonesian in sorted((WORDS_FOLDER / "id").glob("*.txt")):
        for other in ("en", "ja"):
            assert _phrases_in(indonesian) > _phrases_in(WORDS_FOLDER / other / indonesian.name)


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("bensin mtr", "Transport"),
        ("mkn siang", "Makan"),
        ("pulsa ortu", "Tagihan"),
        ("kerak telor", "Makan"),  # was Belanja, from "telor"
        ("tahu gimbal", "Makan"),  # was Belanja, from "tahu"
        ("cek gula", "Kesehatan"),  # was Belanja, from "gula"
        ("sim c", "Transport"),  # a driving licence, as "perpanjang sim"
        ("pasar malam", "Hiburan"),  # a night fair, not the market
        ("kondangan", "Lainnya"),
    ],
)
def test_the_indonesian_lists_place_what_people_type(name: str, category: str) -> None:
    assert starter_category(name) == category


@pytest.mark.parametrize(
    "name",
    [
        "jus apel",
        "es jeruk nipis",
        "teh jahe",
        "tumis bayam",
        "oseng tempe",
        "keripik kentang",
        "sup wortel",
        "sambal tomat",
        "bubur kacang",
        "salad sayur",
        "telur rebus",
        "kentang goreng",
        "tahu kukus",
        "tempe penyet",
        "tempe asam manis",
    ],
)
def test_a_dish_or_drink_word_beats_the_groceries_in_it(name: str) -> None:
    assert starter_category(name) == "Makan"


@pytest.mark.parametrize(
    "name",
    [
        "apel 1kg",
        "jeruk sekilo",
        "bayam 2 ikat",
        "kentang",
        "tomat dan cabai",
        "minyak goreng 2 liter",
        "tepung goreng",
        "panci kukus",
        "teh celup",
        "saus sambal",
    ],
)
def test_groceries_alone_or_with_an_amount_stay_belanja(name: str) -> None:
    assert starter_category(name) == "Belanja"


def test_a_trip_to_a_place_is_the_trip_and_banten_is_the_province() -> None:
    assert starter_category("ongkos ke bromo") == "Transport"
    assert starter_category("bromo") == "Hiburan"
    assert starter_category("tol tangerang banten") == "Transport"


@pytest.mark.parametrize(
    "name",
    [
        "bumbu soto",
        "mangkok bakso",
        "loyang kue",
        "toples kue",
        "rantang nasi",
        "saringan teh",
        "sendok es krim",
        "tusuk bakso",
        "teflon telur dadar",
    ],
)
def test_a_name_that_starts_with_a_thing_for_food_is_belanja(name: str) -> None:
    assert starter_category(name) == "Belanja"


@pytest.mark.parametrize("name", ["nasi kotak ayam", "sate bumbu kacang", "es teh gelas besar"])
def test_a_thing_for_food_later_in_the_name_leaves_the_food(name: str) -> None:
    assert starter_category(name) == "Makan"


def test_a_kitchen_word_moves_only_food_names() -> None:
    assert starter_category("kotak amal masjid") == "Lainnya"


@pytest.mark.parametrize("name", ["bawang goreng", "es batu", "kerupuk mentah", "saos sambal"])
def test_ready_to_cook_groceries_are_belanja(name: str) -> None:
    assert starter_category(name) == "Belanja"


def test_a_caesar_salad_is_food_and_a_caesarean_is_health() -> None:
    assert starter_category("caesar salad ayam") == "Makan"
    assert starter_category("biaya sesar") == "Kesehatan"
    assert starter_category("operasi caesar rs") == "Kesehatan"


@pytest.mark.parametrize(
    "name",
    [
        "jahit rok",
        "permak kemeja",
        "vermak jaket",
        "bordir jilbab",
        "sablon tas",
        "reparasi tas",
        "sol sandal",
        "cuci jaket",
        "setrika baju kiloan",
    ],
)
def test_a_service_on_clothes_or_shoes_goes_where_laundry_goes(name: str) -> None:
    assert starter_category(name) == "Lainnya"


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("mesin jahit portable", "Belanja"),
        ("benang jahit hitam", "Belanja"),
        ("setrika listrik", "Belanja"),
        ("semir rambut", "Belanja"),
        ("cuci motor", "Transport"),
    ],
)
def test_a_service_word_moves_only_a_service(name: str, category: str) -> None:
    assert starter_category(name) == category


@pytest.mark.parametrize(
    "name",
    [
        "mangga latte",
        "jeruk mojito",
        "apel squash",
        "nanas lemonade",
        "stroberi frappe",
        "alpukat float",
        "pisang milkshake",
    ],
)
def test_a_drink_with_a_loanword_name_beats_the_fruit_in_it(name: str) -> None:
    assert starter_category(name) == "Makan"


@pytest.mark.parametrize(
    "name", ["ayam bumbu rujak", "ikan bumbu kuning", "tahu bumbu kacang", "bebek bumbu hitam"]
)
def test_a_dish_in_its_seasoning_is_food(name: str) -> None:
    assert starter_category(name) == "Makan"
