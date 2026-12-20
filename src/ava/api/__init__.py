"""Ava's HTTP API (D19): the one back end the bot, the web and WhatsApp call.

`app.py` builds the FastAPI app and holds the ask route; each other module is one area's
routes (`entries.py`, `holdings.py`, `deletions.py`, `people_telegram.py`, `email.py`, ...).
`shared.py` is what they all share: the state, the caller check and refusals as HTTP;
`problems.py` answers a change Yosan won't keep, for every route at once.
"""
