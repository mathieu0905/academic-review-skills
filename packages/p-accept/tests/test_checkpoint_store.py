"""Resuming a JSONL checkpoint must not join the next result to an unfinished line."""

import pytest

from p_accept.evaluators.base import CheckpointStore


@pytest.mark.parametrize(
    "tail, valid",
    [
        (b'{"cache_key":"last"}\n', True),
        (b'{"cache_key":"last"}', True),
        (b'{"cache_key":"last"', False),
        (b'{"cache_key":"last","text":"\xe4', False),
    ],
)
def test_resume_checkpoint_preserves_complete_records(tmp_path, tail, valid):
    path = tmp_path / "cache.jsonl"
    original = b'{"cache_key":"first"}\n' + tail
    path.write_bytes(original)

    store = CheckpointStore(path)
    assert path.read_bytes() == original
    store.put("next", {"text": "评审"})

    reopened = CheckpointStore(path)
    assert reopened.get("first") == {"cache_key": "first"}
    assert reopened.get("last") == ({"cache_key": "last"} if valid else None)
    assert reopened.get("next")["text"] == "评审"
    data = path.read_bytes()
    assert data.startswith(original)
    assert len(data.splitlines()) == 3


def test_failed_append_does_not_replace_a_cached_result(tmp_path, monkeypatch):
    path = tmp_path / "cache.jsonl"
    store = CheckpointStore(path)
    store.put("paper", {"score": 1})

    def fail_open(*args, **kwargs):
        raise OSError("write failed")

    with monkeypatch.context() as patch:
        patch.setattr(type(path), "open", fail_open)
        with pytest.raises(OSError, match="write failed"):
            store.put("paper", {"score": 2})

    assert store.get("paper") == CheckpointStore(path).get("paper")
