"""The Google Sheet (A6a, D62): a sheet in the person's own Drive that Yosan fills from their
holdings. The design is docs/planning/assets-google-sheet-design.md.

- `google.py`: the four calls to Google's Sheets API, and its errors.
- `link.py`: the sheet's link and the A1 code, and sealing the sheet's id.
- `connect.py`: the checks a shared sheet passes before Yosan builds its tabs.
- `render/`: the two tabs as one batchUpdate, from the worth function (D54).
- `update.py`: one person's update; `queue.py`: the paced loop that drains the queue.
"""
