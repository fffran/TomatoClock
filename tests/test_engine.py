# tests/test_engine.py
import engine


SETTINGS = {"focus": 25, "short": 5, "long": 15, "cycles": 4}


def test_new_timer_paused_at_full_duration():
    t = engine.new_timer("focus", SETTINGS)
    assert t["running"] is False
    assert t["paused_remaining_s"] == 25 * 60
    assert t["completed_focuses"] == 0


def test_start_sets_deadline_and_remaining():
    t = engine.new_timer("focus", SETTINGS)
    t = engine.start(t, SETTINGS, now_ms=1_000_000)
    assert t["running"] is True
    assert t["end_time_ms"] == 1_000_000 + 25 * 60 * 1000
    assert engine.remaining_s(t, 1_000_000, SETTINGS) == 25 * 60
    # 10 秒后剩余 1490 秒（向上取整）
    assert engine.remaining_s(t, 1_010_000, SETTINGS) == 1490


def test_pause_freezes_remaining():
    t = engine.new_timer("focus", SETTINGS)
    t = engine.start(t, SETTINGS, now_ms=1_000_000)
    t = engine.pause(t, SETTINGS, now_ms=1_000_000 + 60_000)
    assert t["running"] is False
    assert t["paused_remaining_s"] == 24 * 60
    # 暂停后时间流逝不影响剩余
    assert engine.remaining_s(t, 1_000_000 + 600_000, SETTINGS) == 24 * 60


def test_reset_restores_full_duration_of_current_mode():
    t = engine.new_timer("focus", SETTINGS)
    t = engine.start(t, SETTINGS, now_ms=1_000_000)
    t = engine.pause(t, SETTINGS, now_ms=1_000_000 + 60_000)
    t = engine.reset(t, SETTINGS)
    assert t["running"] is False
    assert t["paused_remaining_s"] == 25 * 60


def test_focus_complete_goes_to_short_then_long_every_fourth():
    t = engine.new_timer("focus", SETTINGS)
    # 真实循环：专注完成 → 短休，短休完成 → 专注。第 1、2、3 个专注 → 短休
    for expected_short in (1, 2, 3):
        t, ev = engine.advance_on_complete(t, SETTINGS)  # 完成专注
        assert ev == {"type": "focus_completed", "completed_focuses": expected_short}
        assert t["mode"] == "short"
        assert t["paused_remaining_s"] == 5 * 60
        t, ev = engine.advance_on_complete(t, SETTINGS)  # 完成短休
        assert ev == {"type": "rest_completed"}
        assert t["mode"] == "focus"
        assert t["paused_remaining_s"] == 25 * 60
    # 第 4 个专注 → 长休
    t, ev = engine.advance_on_complete(t, SETTINGS)
    assert ev["completed_focuses"] == 4
    assert t["mode"] == "long"
    assert t["paused_remaining_s"] == 15 * 60


def test_rest_complete_returns_to_focus():
    t = engine.new_timer("short", SETTINGS)
    t, ev = engine.advance_on_complete(t, SETTINGS)
    assert ev == {"type": "rest_completed"}
    assert t["mode"] == "focus"


def test_advance_resets_running_and_end_time():
    t = engine.new_timer("focus", SETTINGS)
    t = engine.start(t, SETTINGS, now_ms=1_000_000)
    t, _ = engine.advance_on_complete(t, SETTINGS)
    assert t["running"] is False
    assert t["end_time_ms"] == 0


def test_remaining_floor_at_zero_when_overdue():
    t = engine.new_timer("focus", SETTINGS)
    t = engine.start(t, SETTINGS, now_ms=1_000_000)
    assert engine.remaining_s(t, 1_000_000 + 26 * 60 * 1000, SETTINGS) == 0
