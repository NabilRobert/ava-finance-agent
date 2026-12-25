"""A waiting photo goes only to the wait it came with, within the wait's time (D112), and
no more are kept than the bound allows."""

from bot.waiting_photos import MAX_WAITING_PHOTOS, NAME_WAIT_SECONDS, WaitingPhotos

WAIT = {"status": "needs_name", "draft_id": "wait-1"}
NAMED = {"status": "draft", "draft_id": "wait-1"}


def test_the_named_wait_takes_its_photo() -> None:
    photos = WaitingPhotos[str]()
    photos.keep("person", WAIT, "receipt", now=0.0)
    assert photos.take_for("person", NAMED, now=60.0) == "receipt"


def test_another_draft_never_takes_the_photo_and_it_goes() -> None:
    photos = WaitingPhotos[str]()
    photos.keep("person", WAIT, "receipt", now=0.0)
    assert photos.take_for("person", {"status": "draft", "draft_id": "other"}, now=1.0) is None
    assert photos.take_for("person", NAMED, now=2.0) is None


def test_a_photo_older_than_the_wait_is_not_taken() -> None:
    photos = WaitingPhotos[str]()
    photos.keep("person", WAIT, "receipt", now=0.0)
    assert photos.take_for("person", NAMED, now=NAME_WAIT_SECONDS) is None


def test_no_more_photos_are_kept_than_the_bound() -> None:
    photos = WaitingPhotos[str]()
    for number in range(MAX_WAITING_PHOTOS + 1):
        photos.keep(f"person-{number}", WAIT, "receipt", now=0.0)
    assert len(photos.kept) == MAX_WAITING_PHOTOS
    assert "person-0" not in photos.kept  # the oldest went first


def test_a_wait_with_no_draft_id_keeps_no_photo() -> None:
    photos = WaitingPhotos[str]()
    photos.keep("person", {"status": "needs_name"}, "receipt", now=0.0)
    assert photos.take_for("person", {"status": "draft"}, now=1.0) is None
