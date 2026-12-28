"""The agreement as it stood while v10 was the newest (D106).

v10 was told in chat and never asked for. Since v11 needs acceptance, a run of
`ava-bot tell-terms` finds nobody, so the notice's tests go back to the version people had to
have accepted then.
"""

import pytest

from ava.agreement import acceptance, chat_notice

REQUIRED_BEFORE_V11 = 5


def asked_before_v11(monkeypatch: pytest.MonkeyPatch) -> None:
    for module in (acceptance, chat_notice):
        monkeypatch.setattr(module, "REQUIRED_VERSION", REQUIRED_BEFORE_V11)
