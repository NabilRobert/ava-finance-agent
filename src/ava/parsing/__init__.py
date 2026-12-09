"""Turns Indonesian message text into exact rupiah or yen entries. Pure code: no I/O, no model.

Copied from Project 9's finance tracker (NabilRobert/financed-the-tracker,
tracker/parsing at 254365c, MIT, Arthur's own code): a dependency was not
possible because the two projects pin different versions of shared packages.
Keep changes here small and note them, so the copies can be compared.

Changed since the copy: yen amounts (amount.py, message.py's read_message), and
numbers.py and the slang tables in spelled.py split out of amount.py, and
money_numbers.py split out of message.py.
"""
