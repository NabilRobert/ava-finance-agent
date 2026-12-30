"""Everyday question words of each language Yosan answers in, as data (bug 214), read by
ava/languages.py: known_word_language.

A slip or two ("kpoi", "epxenses") made lingua read a whole question as Tagalog or Turkish,
so it was answered in the wrong language or refused. These words still tell the language.

<code>.txt lists one word per line; a line starting with "#" is a note. A word belongs here
only if it is common in questions and not used in the other list's language or in the
languages Yosan refuses: "total" and "top" are Indonesian too, and "in" and "a" are Italian
and Spanish. Loading fails if a word sits in two lists. Words are general knowledge, never
taken from anyone's messages.
"""
