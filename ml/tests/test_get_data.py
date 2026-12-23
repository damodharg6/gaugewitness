import hashlib
from pathlib import Path

import pytest
from gaugewitness_ml.get_data import FILES, File, fetch, fingerprint, missing


def test_every_address_is_safe_and_every_file_has_a_fingerprint() -> None:
    assert all(f.url.startswith("https://") and len(f.sha256) == 64 for f in FILES)
    assert len({f.place for f in FILES}) == len(FILES)


def test_a_changed_file_is_refused_and_leaves_nothing_behind(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text("right")
    wrong = File("a/b.txt", source.as_uri(), "0" * 64)
    with pytest.raises(ValueError, match="not the file"):
        fetch(wrong, tmp_path)
    assert list((tmp_path / "a").iterdir()) == []
    good = File("a/b.txt", source.as_uri(), hashlib.sha256(b"right").hexdigest())
    fetch(good, tmp_path)
    assert fingerprint(tmp_path / "a" / "b.txt") == good.sha256


def test_only_missing_files_are_loaded(tmp_path: Path) -> None:
    assert len(list(missing(tmp_path))) == len(FILES)
