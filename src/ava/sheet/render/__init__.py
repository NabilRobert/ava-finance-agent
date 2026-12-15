"""The two tabs as one batchUpdate (design, section 2): everything the next full write sends.

`render_update(view)` returns the requests, in order: the spreadsheet's locale, each tab's
name in the sheet's language, then both tabs cleared and rewritten, values and formats per
range. Google applies a batch all or nothing, so a half-written sheet can't happen. The
input is a SheetView; nothing here reads the database or calls Google.
"""

from ava.sheet.render.view import SheetView

__all__ = ["SheetView"]
