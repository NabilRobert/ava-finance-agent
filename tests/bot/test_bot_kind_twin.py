"""A person's own kind named like one of Yosan's (made before D103 added "Obligasi") never
gives two buttons that read alike: Yosan's is marked as Yosan's (bug 108)."""

import uuid

from ava.metadata.vocabulary import HoldingSide
from bot.asset_button_data import ShowKinds
from bot.asset_cards import kind_buttons
from bot.asset_lines import ID


def _labels(own: list[str]) -> list[str]:
    shown = ShowKinds(draft_id=uuid.uuid4(), side=HoldingSide.OWNED)
    markup = kind_buttons(shown, own, ID, "➕ Jenis baru")
    return [button.text for row in markup.inline_keyboard for button in row]


def test_yosans_kind_is_marked_when_an_own_kind_has_its_name() -> None:
    labels = _labels(["obligasi ", "Saham"])
    assert "Obligasi (Yosan)" in labels
    assert labels.count("obligasi ") == 1


def test_yosans_kinds_keep_their_plain_names_otherwise() -> None:
    labels = _labels(["Saham"])
    assert "Obligasi" in labels
    assert not [label for label in labels if "(Yosan)" in label]
