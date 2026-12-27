"""The starter word lists as data (D123): one folder per language, and one for brands.

Each <folder>/<category>.txt lists phrases for one spending category, one per line, as
people write them; a line starting with "#" is a note. starter_words.py reads them all,
folded (name_matching.py: fold_name), so capitals, widths and hiragana don't matter.

To add a word, put it in the file of its language and category. Leave a word out when it
can mean two things ("apple", a bare "gas"), unless a phrase settles it ("gas elpiji",
"water bill"). A phrase may sit in one category only: loading fails otherwise, and
tests/ava/parsing/test_starter_words.py says which.
"""
