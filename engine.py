# engine.py
MODES = ("focus", "short", "long")

DURATION_KEYS = {"focus": "focus", "short": "short", "long": "long"}


def mode_duration(mode, settings):
    return settings[DURATION_KEYS[mode]] * 60  # 秒


def new_timer(mode, settings):
    return {
        "mode": mode,
        "running": False,
        "end_time_ms": 0,
        "paused_remaining_s": mode_duration(mode, settings),
        "completed_focuses": 0,
    }


def remaining_s(t, now_ms, settings):
    if t["running"]:
        return max(0, (t["end_time_ms"] - now_ms + 999) // 1000)
    return t["paused_remaining_s"]


def start(t, settings, now_ms):
    t = dict(t)
    # 先按暂停态计算剩余（paused_remaining_s），再置 running，否则 remaining_s 读到旧的 end_time_ms=0
    t["end_time_ms"] = now_ms + remaining_s(t, now_ms, settings) * 1000
    t["running"] = True
    return t


def pause(t, settings, now_ms):
    t = dict(t)
    t["paused_remaining_s"] = remaining_s(t, now_ms, settings)
    t["running"] = False
    return t


def reset(t, settings):
    return new_timer(t["mode"], settings)


def _next_mode_after_complete(t, settings):
    if t["mode"] == "focus":
        completed = t["completed_focuses"] + 1
        return ("long" if completed % settings["cycles"] == 0 else "short"), completed
    return "focus", t["completed_focuses"]


def advance_on_complete(t, settings):
    """段计时到 0：推进到下一模式，返回（新状态, 事件）。"""
    nmode, completed = _next_mode_after_complete(t, settings)
    event = (
        {"type": "focus_completed", "completed_focuses": completed}
        if t["mode"] == "focus"
        else {"type": "rest_completed"}
    )
    t = dict(t)
    t["mode"] = nmode
    t["completed_focuses"] = completed
    t["running"] = False
    t["end_time_ms"] = 0
    t["paused_remaining_s"] = mode_duration(nmode, settings)
    return t, event
