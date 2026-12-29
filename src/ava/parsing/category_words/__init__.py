"""The starter word lists as data (D123): one folder per language, and one for brands.

Each <folder>/<category>.txt lists phrases for one spending category, one per line, as
people write them; a line starting with "#" is a note. starter_words.py reads them all,
folded (name_matching.py: fold_name), so capitals, widths and hiragana don't matter.

To add a word, put it in the file of its language and category. Leave a word out when it
can mean two things ("apple", a bare "gas"), unless a phrase settles it ("gas elpiji",
"water bill"). A phrase may sit in one category only: loading fails otherwise, and
tests/ava/parsing/test_starter_words.py says which.

A line starting with "@" is a place: a shop, a hospital, a cinema ("@bioskop"). It names its
category only when nothing else in the name does, and a word inside it doesn't count, so
"popcorn bioskop" is food and "train station udon" isn't a train. Brands of shops and
marketplaces are places too ("@indomaret"). A place people travel to is one as well
("@bromo"), so "ongkos ke bromo" is the trip.

dish_words.txt, beside the folders, lists the words that make a name a dish or a drink:
"jus semangka" is Makan though "semangka" is Belanja. kitchen_words.txt lists the first
words of things for food ("gelas jus" is Belanja), service_words.txt those of services on
clothes or shoes ("jahit celana" is Lainnya). kind_words.py reads all three.
"""
