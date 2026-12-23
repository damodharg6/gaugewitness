import json

import pytest
from gaugewitness_ml import paths, photos

pytestmark = pytest.mark.skipif(
    not (paths.PHOTOS / "labels.jsonl").exists(), reason="needs the photos from `make data`"
)


def test_no_photographer_is_in_two_splits() -> None:
    with (paths.PHOTOS / "labels.jsonl").open() as lines:
        author = {r["file_name"]: r["author"].strip().lower() for r in map(json.loads, lines)}
    seen: dict[str, set[str]] = {}
    for photo in photos.load():
        seen.setdefault(photo.split, set()).add(author[photo.name])
    assert not seen["train"] & seen["test"]
    assert not seen["check"] & seen["test"]
    assert not seen["train"] & seen["check"]


def test_every_test_photo_has_a_reading_and_both_ends_of_the_scale() -> None:
    for photo in photos.load():
        if photo.split == "test":
            assert photo.fraction == photo.fraction
            assert (photo.points[[0, 1, 2, 6]] == photo.points[[0, 1, 2, 6]]).all()
