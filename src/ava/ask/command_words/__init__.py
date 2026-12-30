"""Real words one letter from a command (D158), so ask/command_slips.py never asks about one.

real_words.txt lists them, one per line, both languages together: "lapar" is hungry, not
"lapor". The other word lists (categories, questions, small talk) are checked in code; this
file holds only what none of them knows. Adding a command there means looking for its
neighbours here.
"""
