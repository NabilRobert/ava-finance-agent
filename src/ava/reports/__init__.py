"""Reports and ideas people send, and the admin's inbox for them (D98).

- `vocabulary.py`: the fixed words: kinds, channels, statuses and the fixed replies.
- `sending.py`: a person sending one, checked and counted.
- `inbox.py`: the admin reading, marking and answering them.
- `notices.py`: a fixed reply owed to a WhatsApp-only person, told with their next reply.
- `alert.py`: the admin's Telegram alert for each new report.

The purge (`deletion/retention.py`) deletes a done report 90 days after it closed.
"""
