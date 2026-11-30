"""The ratchet file: sorted unique keys; no file means no baseline; a foreign file is refused."""

import json

import pytest

from dac.adapters.store.baseline import SCHEMA, read_baseline, write_baseline
from dac.core.errors import ConfigError


def test_round_trip_is_sorted_and_unique(tmp_path):
    path = tmp_path / ".dac" / "baseline.json"
    write_baseline(path, ["upward:b->a", "unregistered:x", "upward:b->a"])
    assert json.loads(path.read_text()) == {"schema": SCHEMA,
                                            "violations": ["unregistered:x", "upward:b->a"]}
    assert read_baseline(path) == {"unregistered:x", "upward:b->a"}
    assert not path.with_name("baseline.json.tmp").exists()


def test_missing_baseline_is_none(tmp_path):
    assert read_baseline(tmp_path / "absent.json") is None


def test_foreign_file_is_refused(tmp_path):
    path = tmp_path / "baseline.json"
    path.write_text('{"schema": "other/1", "violations": []}')
    with pytest.raises(ConfigError, match="not a dac-baseline/1 file"):
        read_baseline(path)
