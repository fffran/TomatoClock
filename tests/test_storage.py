import json
import os
from pathlib import Path

import storage


def test_default_data_shape(tmp_path):
    d = storage.default_data()
    assert set(d) == {"settings", "tasks", "stats", "totalPomodoros", "streak", "lastActiveDate"}
    assert d["settings"] == storage.default_settings()
    assert d["tasks"] == []
    assert d["stats"] == {}


def test_load_missing_file_returns_default(tmp_path):
    assert storage.load_data(tmp_path) == storage.default_data()
    assert (tmp_path / "data.json").exists()


def test_save_then_load_roundtrip(tmp_path):
    d = storage.default_data()
    d["totalPomodoros"] = 7
    storage.save_data(d, tmp_path)
    assert storage.load_data(tmp_path)["totalPomodoros"] == 7


def test_load_corrupt_file_backs_up_and_defaults(tmp_path):
    (tmp_path / "data.json").write_text("{ not valid json !!!", encoding="utf-8")
    loaded = storage.load_data(tmp_path)
    assert loaded == storage.default_data()
    assert (tmp_path / "data.json.bak").exists()


def test_load_invalid_utf8_backs_up_and_defaults(tmp_path):
    (tmp_path / "data.json").write_bytes(b"\xff\xfe\x00\x80garbage")
    loaded = storage.load_data(tmp_path)
    assert loaded == storage.default_data()
    assert (tmp_path / "data.json.bak").exists()


def test_load_non_object_json_backs_up_and_defaults(tmp_path):
    (tmp_path / "data.json").write_text("[1, 2, 3]", encoding="utf-8")
    loaded = storage.load_data(tmp_path)
    assert loaded == storage.default_data()
    assert (tmp_path / "data.json.bak").exists()


def test_record_pomodoro_increments_and_streak(tmp_path):
    d = storage.default_data()
    d = storage.record_pomodoro(d, "2026-08-01")
    d = storage.record_pomodoro(d, "2026-08-01")
    assert d["stats"]["2026-08-01"] == 2
    assert d["totalPomodoros"] == 2
    assert d["streak"] == 1  # 同日不重复计数

    d = storage.record_pomodoro(d, "2026-08-02")
    assert d["streak"] == 2  # 连续昨天
    d = storage.record_pomodoro(d, "2026-08-05")
    assert d["streak"] == 1  # 断档重置
    assert d["lastActiveDate"] == "2026-08-05"


def test_record_pomodoro_does_not_mutate_input():
    d = storage.default_data()
    storage.record_pomodoro(d, "2026-08-01")
    assert d["totalPomodoros"] == 0  # 入参不可变
