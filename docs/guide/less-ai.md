# Less AI: categories from words (D123)

Most entries used to need a paid model call to get a category. Only 97 words were listed,
all Indonesian, so "lunch", "ランチ" and "kopi kenangan" went to the model. Now about
1,280 phrases in Indonesian, English, Japanese and brand names place most names on their
own. A name the lists can't place still goes to the model. When the person keeps the
model's guess, Yosan learns that name for them, so the same name never costs twice.

## What the person sees

Nothing new. The draft card shows a category as before, and the person can change it as
before. It is just right more often, and it arrives without waiting for a model.

## The flow: "ランチ 1200円"

```mermaid
flowchart LR
    A[Entry's name] --> B[Taught words and own categories]
    B --> C[Starter lists]
    C --> D[Shared words, then the model]
```

1. `entries/drafts.py: _read_message` reads the message and calls
   `entries/categories.py: choose_category` with the name "ランチ".
2. `categories.py: category_without_model` tries three steps in order:
   1. `entries/taught_words.py: remembered_category`: what this owner taught. Their
      corrections come first, then the guesses they kept; in each, the whole name before
      its words.
   2. `categories.py: own_category_in`: one of the owner's own categories named inside
      the entry's name. "makanan kucing" goes in their "Kucing", not Belanja (D60).
   3. `parsing/starter_words.py: starter_category`: the starter lists. Income uses its
      salary words instead, as before.
3. The lists fold the name first (`parsing/name_matching.py: fold_name`): widths as they
   look, lower case, and hiragana as katakana. "ﾗﾝﾁ", "らんち" and "ランチ" are one word.
4. `name_matching.py: phrase_in_name` finds the listed phrases in it:
   - Latin phrases match whole words only ("kos" is not found in "kosmetik"), and may
     take a plural "s" or "es".
   - Japanese phrases match anywhere inside the name. There is no tokenizer.
   - The longest phrase wins, then the one first in the name.
   - The head is searched first (`head_of`): what comes before "di", "ke", "at", "to"
     or "for", or after Japanese の between two words. So "taksi ke rumah sakit" is
     Transport and "映画館のポップコーン" is Makan.
5. "ランチ" is in `category_words/ja/makan.txt`, so the draft is Makan and no model is
   asked. Lainnya has words of its own ("zakat", "haircut", "散髪"), so those names skip
   the model too.
6. Otherwise `shared_category` (D81) and then the model's guess (`_guess`) are tried, as
   before. A guess comes back as `Chosen(category, is_guess=True)`, and the draft row
   stores `is_category_guessed`.

## Learning a kept guess

When the person saves a draft without changing its category,
`entries/confirm.py: _final_category` calls `taught_words.py: learn_kept_guess` if the
draft's category was the model's guess:

- The whole name is learned at once, as `taught_by = 'guess'`.
- A single word of a longer name is learned only once a different kept name agrees, in
  the same category (`_another_name_agrees`). Keeping "avengers doomsday" teaches only
  "avengers doomsday". Keeping "avengers endgame" too also teaches "avengers".
- Lainnya and Pemasukan Lain are never learned from a guess.
- A guess never replaces a correction. A correction (`remember_category`) always replaces
  a guess.
- Only corrections count toward the shared words (`shared_words.py: _agreement`). Three
  people keeping one wrong guess would otherwise share the model's mistake.
- Deleting a person or business deletes all their taught words (`deletion/rows.py`).

## The edges

- A word that means two things is left out ("apple", a bare "gas"). A phrase that settles
  it is listed instead ("gas elpiji", "water bill").
- A phrase may sit in one category only. Loading fails otherwise, naming both, and
  `tests/ava/parsing/test_starter_words.py` checks it.
- A name longer than 40 characters is not learned as a whole, only by its words.
- Japanese names were never learned before, because `words_of` read only a to z. They are
  now, one run of Japanese letters being one word.
- Migration 0075 gave every existing taught word `taught_by = 'correction'`. Drafts
  already waiting have `is_category_guessed = false`, so nothing is learned from them.

## Measured

| Set | Placed without the model | Wrong |
|---|---|---|
| Before, 40 names per language | id 19, en 4, ja 0 | |
| Practice set, id (115 scored) | 115 (100%) | 0 |
| Practice set, en (115 scored) | 113 (98.3%) | 0 |
| Practice set, ja (115 scored) | 113 (98.3%) | 0 |

The words were written with the practice set in view, so the sealed set, which the bug
hunter scores, is the honest number. The bar is 85% placed and at most 2% wrong per
language.

## Where to change things

- **Add a word:** the file of its language and category in
  `src/ava/parsing/category_words/` (see that folder's `__init__.py`).
- **Add a place word:** `PLACE_WORDS` in `src/ava/parsing/name_matching.py`.
- **How long a whole name may be to be learned:** `MAX_WORD_LENGTH` in
  `src/ava/entries/taught_words.py` (the column's size).

## Glossary

| Term | Meaning | Where |
|---|---|---|
| Starter lists | The phrases that place a name in a category without the model, one file per language and category | `src/ava/parsing/category_words/`, `starter_words.py` |
| Folding | Writing a name the way the lists compare it: widths, case and hiragana made alike | `name_matching.py: fold_name` |
| Head | The part of a name that says what was bought, searched first | `name_matching.py: head_of` |
| Kept guess | A model's category the person saved unchanged; learned for that owner only | `taught_words.py: learn_kept_guess`, `category_words.taught_by` |
