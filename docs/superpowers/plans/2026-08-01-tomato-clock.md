# 番茄钟桌面应用 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个 Windows 番茄钟桌面应用：HTML/CSS/JS 前端 + pywebview 壳，支持核心计时、任务、统计折线图、通知与声音、深浅主题、托盘/置顶/迷你模式，打包为 .exe。

**Architecture:** Python 持有权威计时引擎（engine.py）与数据层（storage.py），前端只渲染并发送命令。pywebview 创建主窗与迷你窗，Python 通过 `evaluate_js` 推送完成事件、通过 API 桥响应前端命令。数据存应用目录 `data/data.json`。

**Tech Stack:** Python 3.12 · pywebview 6.2.1 · 原生 HTML/CSS/JS（无构建步骤）· pytest 9.1.1 · PyInstaller

## 设计偏离说明（相对设计规范）

- 规范写"计时逻辑在前端"。为满足**托盘常驻、迷你窗同步、后台到点通知**，改为 **Python 侧权威计时**：前端 `app.js` 每 500ms 轮询 `timer_state()` 渲染，开始/暂停/跳过调用 Python API；Python 在截止时刻触发生成事件。这样隐藏窗口、迷你窗、托盘均共享同一计时源，且完成事件由 Python 可靠触发（不会被 WebView 后台节流）。纯逻辑在 `engine.py`，pytest 覆盖。
- 内置提示音用 `chime.wav`（Python 脚本生成，免外部资源），替代规范中的 `chime.mp3`。

## 全局约束

- Python 版本 >= 3.12（本机 3.12.9），pywebview 固定 `==6.2.1`。
- 数据文件固定位于**应用所在目录** `data/data.json`（不写 C 盘）；源码运行时 = 项目根目录，打包后 = exe 同目录。
- 配色严格遵守规范第 2 节色值，深色模式为规范推导的暖咖啡变体，禁止引入新色相。
- 界面文案使用中文。
- 所有 Python 核心模块无 GUI 依赖，可被 pytest 直接测试；pytest 已装（9.1.1）。
- 提交信息格式：`feat:` / `fix:` / `chore:` / `docs:` 前缀，每次任务结束提交一次。
- `static/app.js`：Task 3 创建 `DOMContentLoaded` 回调；Task 4-7 的所有追加 JS 代码都写在该回调**内部末尾**（共享作用域），不要新增外层脚本。主题偏好统一持久化在 `data.json` 的 `settings.theme`，禁止用 localStorage。

---

### Task 1: 数据层 storage.py

**Files:**
- Create: `storage.py`
- Test: `tests/test_storage.py`

**Interfaces:**
- Produces:
  - `data_dir() -> pathlib.Path` — 应用数据目录（应用目录/data）
  - `default_data() -> dict` — 空数据骨架
  - `default_settings() -> dict` — 默认设置
  - `load_data(data_dir=None) -> dict` — 读数据；缺失/损坏时备份 .bak 并返回默认
  - `save_data(data, data_dir=None) -> None` — 原子写入
  - `record_pomodoro(data, day: str) -> dict` — 记录一个完成番茄，返回新 dict（深拷贝，不改入参）
- Consumes: 无

- [ ] **Step 1: 写失败测试**

```python
# tests/test_storage.py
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
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_storage.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'storage'`）

- [ ] **Step 3: 写最小实现**

```python
# storage.py
import json
import os
import sys
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

DATA_DIR_NAME = "data"
DATA_FILE_NAME = "data.json"


def data_dir():
    """应用数据目录：打包后为 exe 同目录 /data，源码运行为项目根 /data。"""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent
    return base / DATA_DIR_NAME


def default_settings():
    return {
        "focus": 25, "short": 5, "long": 15, "cycles": 4, "weeklyGoal": 35,
        "sound": True, "customSoundPath": "", "theme": "auto",
        "onTop": False, "autoStartNext": False,
    }


def default_data():
    return {
        "settings": default_settings(),
        "tasks": [],
        "stats": {},
        "totalPomodoros": 0,
        "streak": 0,
        "lastActiveDate": None,
    }


def _file_for(data_dir_override):
    return (Path(data_dir_override) if data_dir_override else data_dir()) / DATA_FILE_NAME


def load_data(data_dir_override=None):
    """读数据；文件缺失返回默认，损坏则备份为 .bak 并返回默认。"""
    path = _file_for(data_dir_override)
    if not path.exists():
        result = default_data()
        save_data(result, data_dir_override)
        return result
    try:
        with open(path, encoding="utf-8") as f:
            loaded = json.load(f)
        # 合并默认字段，防止旧数据缺键
        merged = default_data()
        merged.update(loaded)
        merged["settings"] = {**default_settings(), **loaded.get("settings", {})}
        return merged
    except (json.JSONDecodeError, OSError, TypeError):
        try:
            os.replace(path, Path(str(path) + ".bak"))
        except OSError:
            pass
        result = default_data()
        save_data(result, data_dir_override)
        return result


def save_data(data, data_dir_override=None):
    """原子写入：先写临时文件再替换。"""
    dir_path = Path(data_dir_override) if data_dir_override else data_dir()
    dir_path.mkdir(parents=True, exist_ok=True)
    target = dir_path / DATA_FILE_NAME
    tmp = dir_path / (DATA_FILE_NAME + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, target)


def record_pomodoro(data, day):
    """记录一个完成番茄，返回新数据（不修改入参）。"""
    data = deepcopy(data)
    data.setdefault("stats", {})
    data["stats"][day] = data["stats"].get(day, 0) + 1
    data["totalPomodoros"] = data.get("totalPomodoros", 0) + 1

    last = data.get("lastActiveDate")
    today = date.fromisoformat(day)
    if last is None:
        data["streak"] = 1
    elif last == day:
        pass
    elif date.fromisoformat(last) == today - timedelta(days=1):
        data["streak"] = data.get("streak", 0) + 1
    else:
        data["streak"] = 1
    data["lastActiveDate"] = day
    return data
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_storage.py -v`
Expected: 全部 PASS

- [ ] **Step 5: 提交**

```bash
git add storage.py tests/test_storage.py
git commit -m "feat: 添加数据层 storage.py 与测试（默认数据/原子读写/损坏兜底/番茄统计）"
```

---

### Task 2: 计时引擎 engine.py

**Files:**
- Create: `engine.py`
- Test: `tests/test_engine.py`

**Interfaces:**
- Consumes: `storage.default_settings()` 的 settings 结构（键：focus/short/long/cycles）
- Produces:
  - `MODES: tuple[str, ...]` = `("focus", "short", "long")`
  - `new_timer(mode, settings) -> dict` — 初始状态
  - `remaining_s(t, now_ms, settings) -> int` — 当前剩余秒（running 按 end_time 计算，否则用 paused_remaining_s）
  - `start(t, settings, now_ms) -> dict`、`pause(t, settings, now_ms) -> dict`、`reset(t, settings) -> dict` — 返回新状态
  - `advance_on_complete(t, settings) -> (dict, dict)` — 段到 0 时推进，返回（新状态, 事件）
  - 状态 dict 结构：`{"mode": str, "running": bool, "end_time_ms": int, "paused_remaining_s": int, "completed_focuses": int}`

- [ ] **Step 1: 写失败测试**

```python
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
    # 第 1、2、3 次完成 → short
    for expected_short in (1, 2, 3):
        t, ev = engine.advance_on_complete(t, SETTINGS)
        assert ev == {"type": "focus_completed", "completed_focuses": expected_short}
        assert t["mode"] == "short"
        assert t["paused_remaining_s"] == 5 * 60
    # 第 4 次完成 → long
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
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_engine.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'engine'`）

- [ ] **Step 3: 写最小实现**

```python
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
    t["running"] = True
    t["end_time_ms"] = now_ms + remaining_s(t, now_ms, settings) * 1000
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
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_engine.py -v`
Expected: 全部 PASS

- [ ] **Step 5: 提交**

```bash
git add engine.py tests/test_engine.py
git commit -m "feat: 添加计时引擎 engine.py（截止时间算法/模式推进/轮次）与测试"
```

---

### Task 3: 前端骨架 + 最小可运行主窗

**Files:**
- Create: `static/index.html`
- Create: `static/style.css`
- Create: `static/app.js`
- Create: `main.py`
- Create: `requirements.txt`

**Interfaces:**
- Consumes: `storage.load_data/save_data`、`engine.new_timer/start/pause/reset/advance_on_complete/remaining_s`、`storage.record_pomodoro`
- Produces:
  - `main.py` 的 `Api` 类方法（JS 经 `window.pywebview.api.*` 调用，返回自动 JSON 序列化）：
    - `get_data() -> dict`、`save_data(payload: dict) -> dict`
    - `timer_start() -> dict`、`timer_pause() -> dict`、`timer_skip() -> dict`、`timer_reset() -> dict`
    - `timer_state() -> dict`（含 `remaining_s`、`mode`、`running`、`completed_focuses`、`total_s`）
  - 前端 `window` 全局约定：`data-theme` 属性切换主题；`app.js` 暴露 `window.onTimerCompleted(evt)` 供 Python `evaluate_js` 回调

- [ ] **Step 1: 写最小可运行前端骨架（index.html）**

```html
<!-- static/index.html -->
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>番茄钟</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <div class="app">
    <header class="topbar">
      <div class="brand">🍅 番茄钟</div>
      <nav class="tabs">
        <button class="tab active" data-view="timer">计时</button>
        <button class="tab" data-view="tasks">任务</button>
        <button class="tab" data-view="stats">统计</button>
        <button class="tab" data-view="settings">设置</button>
      </nav>
      <div class="top-actions">
        <button id="btn-theme" title="深浅主题">◐</button>
        <button id="btn-pin" title="置顶">📌</button>
      </div>
    </header>
    <main>
      <section id="view-timer" class="view active"><!-- Task 4 填充 --></section>
      <section id="view-tasks" class="view"><!-- Task 5 填充 --></section>
      <section id="view-stats" class="view"><!-- Task 6 填充 --></section>
      <section id="view-settings" class="view"><!-- Task 7 填充 --></section>
    </main>
  </div>
  <script src="app.js"></script>
</body>
</html>
```

- [ ] **Step 2: 写主题样式（style.css 完整变量 + 基础布局）**

```css
/* static/style.css */
:root {
  --primary-100: #FF7F50;
  --primary-200: #dd6236;
  --primary-300: #8f1e00;
  --accent-100: #8B4513;
  --accent-200: #ffd299;
  --bg-100: #F7EEDD;
  --bg-200: #ede4d3;
  --bg-300: #c4bcab;
  --text-100: #000000;
  --text-200: #2c2c2c;
  --card: #ffffff;
  --ring-track: #ede4d3;
  --chip-bg: #ffffff;
  --shadow: 0 6px 24px rgba(139, 69, 19, .10);
}
[data-theme="dark"] {
  --primary-100: #FF7F50;
  --primary-200: #FF8C5A;
  --primary-300: #8f1e00;
  --accent-100: #8B4513;
  --accent-200: #ffd299;
  --bg-100: #2A2118;
  --bg-200: #3A3026;
  --bg-300: #4A3E30;
  --text-100: #F7EEDD;
  --text-200: #c4bcab;
  --card: #3A3026;
  --ring-track: #4A3E30;
  --chip-bg: #4A3E30;
  --shadow: 0 6px 24px rgba(0, 0, 0, .35);
}

* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: "Segoe UI", "Microsoft YaHei", system-ui, sans-serif;
  background: var(--bg-100);
  color: var(--text-100);
  transition: background .25s, color .25s;
  user-select: none;
}
.app { max-width: 720px; margin: 0 auto; padding: 18px 20px 30px; }
.topbar { display: flex; align-items: center; gap: 14px; margin-bottom: 20px; }
.brand { font-size: 17px; font-weight: 600; }
.tabs { display: flex; gap: 6px; margin-left: auto; }
.tab {
  border: none; background: transparent; color: var(--text-200);
  padding: 6px 14px; border-radius: 16px; cursor: pointer; font-size: 13px;
  transition: background .15s, color .15s;
}
.tab:hover { background: var(--bg-200); }
.tab.active { background: var(--primary-100); color: #fff; font-weight: 600; }
.top-actions { display: flex; gap: 6px; }
.top-actions button {
  border: 1px solid var(--bg-300); background: transparent; color: var(--text-200);
  width: 32px; height: 32px; border-radius: 50%; cursor: pointer; font-size: 14px;
}
.view { display: none; }
.view.active { display: block; }
```

- [ ] **Step 3: 写最小 app.js（视图切换 + 主题切换）**

```javascript
// static/app.js
document.addEventListener('DOMContentLoaded', () => {
  // 视图切换
  document.querySelectorAll('.tab').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById('view-' + btn.dataset.view).classList.add('active');
      if (btn.dataset.view === 'stats') window.renderStats && renderStats();
    });
  });

  // 主题切换（auto/light/dark 三态循环），持久化到 data.json settings.theme
  async function applyTheme(t) {
    const dark = t === 'dark' || (t === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
    return t;
  }
  document.getElementById('btn-theme').addEventListener('click', async () => {
    const data = await window.pywebview.api.get_data();
    const cur = data.settings.theme || 'auto';
    const next = { auto: 'light', light: 'dark', dark: 'auto' }[cur];
    await window.pywebview.api.set_theme(next);
    applyTheme(next);
  });
  applyTheme('auto');
});
```

- [ ] **Step 4: 写最小 main.py + requirements.txt，运行确认能启动**

```python
# main.py
import time
from pathlib import Path

import webview

import engine
import storage

BASE_DIR = Path(__file__).resolve().parent
INDEX_URL = str(BASE_DIR / "static" / "index.html")


class Api:
    def __init__(self):
        self._data = storage.load_data()
        self._settings = self._data["settings"]
        self._timer = engine.new_timer("focus", self._settings)
        self._windows = {"main": None, "mini": None}

    def get_data(self):
        return self._data

    def save_data(self, payload):
        self._data = payload
        storage.save_data(self._data)
        return self._data

    def set_theme(self, theme):
        """持久化主题偏好（auto/light/dark）到 settings.theme。"""
        self._data.setdefault("settings", {})["theme"] = theme
        storage.save_data(self._data)
        return {"ok": True}

    # ---- 计时命令 ----
    def timer_start(self):
        self._timer = engine.start(self._timer, self._settings, int(time.time() * 1000))
        return self.timer_state()

    def timer_pause(self):
        self._timer = engine.pause(self._timer, self._settings, int(time.time() * 1000))
        return self.timer_state()

    def timer_skip(self):
        self._timer, _ = engine.advance_on_complete(self._timer, self._settings)
        return self.timer_state()

    def timer_reset(self):
        self._timer = engine.reset(self._timer, self._settings)
        return self.timer_state()

    def timer_state(self):
        s = dict(self._timer)
        s["remaining_s"] = engine.remaining_s(self._timer, int(time.time() * 1000), self._settings)
        s["total_s"] = engine.mode_duration(self._timer["mode"], self._settings)
        return s


def main():
    api = Api()
    window = webview.create_window(
        "番茄钟", INDEX_URL,
        width=760, height=640, min_size=(520, 420),
        js_api=api, background_color="#F7EEDD",
    )
    api._windows["main"] = window
    webview.start(debug=True)


if __name__ == "__main__":
    main()
```

```text
# requirements.txt
pywebview==6.2.1
```

Run: `python -m pip install -r requirements.txt && python main.py`
Expected: 窗口打开显示顶栏 + 4 个 tab，点击可切换视图、点击 ◐ 可切换深浅主题。（需手动关闭窗口退出）

- [ ] **Step 5: 提交**

```bash
git add static/index.html static/style.css static/app.js main.py requirements.txt
git commit -m "feat: 前端骨架（视图切换/深浅主题）+ 最小可运行 pywebview 主窗"
```

---

### Task 4: 计时页 UI（完整交互）

**Files:**
- Modify: `static/index.html`（填充 `#view-timer`）
- Modify: `static/style.css`（计时页样式）
- Modify: `static/app.js`（计时轮询与按钮命令）

**Interfaces:**
- Consumes: `Api.timer_start/timer_pause/timer_skip/timer_reset/timer_state`（Task 3）；`Api.get_data` 中 tasks 用于显示当前任务
- Produces: 计时页完整交互；`window.onTimerCompleted(evt)` 回调（Python 完成时调用，本任务先实现前端侧逻辑）

- [ ] **Step 1: 填充计时页 HTML**

```html
<!-- 替换 index.html 中 <section id="view-timer"> -->
<section id="view-timer" class="view active">
  <div class="mode-tabs">
    <button class="mode-tab active" data-mode="focus">专注</button>
    <button class="mode-tab" data-mode="short">短休</button>
    <button class="mode-tab" data-mode="long">长休</button>
  </div>
  <div class="clock-wrap">
    <svg id="ring" width="280" height="280" viewBox="0 0 280 280">
      <circle id="ring-track" cx="140" cy="140" r="124" fill="none" stroke="var(--ring-track)" stroke-width="10"/>
      <circle id="ring-progress" cx="140" cy="140" r="124" fill="none" stroke="var(--primary-100)" stroke-width="10"
        stroke-linecap="round" transform="rotate(-90 140 140)"
        stroke-dasharray="779.1" stroke-dashoffset="0"/>
    </svg>
    <div class="clock-center">
      <div id="time-text" class="time-text">25:00</div>
      <div id="round-text" class="round-text">第 0 / 4 轮</div>
    </div>
  </div>
  <div class="timer-controls">
    <button id="btn-start" class="btn btn-primary">开始</button>
    <button id="btn-skip" class="btn">跳过</button>
    <button id="btn-reset" class="btn">重置</button>
  </div>
  <div class="task-badges">
    <span class="badge" id="badge-today">今日 0 🍅</span>
    <span class="badge" id="badge-task">当前任务：无</span>
  </div>
</section>
```

- [ ] **Step 2: 添加计时页样式**

```css
/* 追加到 style.css */
.mode-tabs { display: flex; gap: 8px; justify-content: center; margin-bottom: 18px; }
.mode-tab {
  border: 1px solid var(--bg-300); background: transparent; color: var(--text-200);
  padding: 7px 20px; border-radius: 20px; cursor: pointer; font-size: 14px;
}
.mode-tab.active { background: var(--primary-100); border-color: var(--primary-100); color: #fff; font-weight: 600; }
.clock-wrap { position: relative; width: 280px; height: 280px; margin: 0 auto 18px; }
.clock-wrap svg { display: block; }
.clock-center {
  position: absolute; inset: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 4px;
}
.time-text { font-size: 58px; font-weight: 300; letter-spacing: .02em; font-variant-numeric: tabular-nums; }
.round-text { font-size: 13px; color: var(--text-200); opacity: .8; }
.timer-controls { display: flex; gap: 12px; justify-content: center; margin-bottom: 16px; }
.btn {
  border: 1px solid var(--bg-300); background: transparent; color: var(--text-200);
  padding: 10px 26px; border-radius: 26px; font-size: 15px; cursor: pointer;
}
.btn-primary { background: var(--primary-200); border-color: var(--primary-200); color: #fff; font-weight: 600; }
.btn-primary:hover { background: var(--primary-100); }
.task-badges { display: flex; gap: 10px; justify-content: center; }
.badge { background: var(--chip-bg); color: var(--text-200); padding: 6px 16px; border-radius: 18px; font-size: 13px; box-shadow: var(--shadow); }
```

- [ ] **Step 3: 实现计时页 JS（轮询 + 命令 + 圆环 + 完成回调）**

```javascript
// 追加到 app.js（DOMContentLoaded 内部末尾）
const RING_C = 2 * Math.PI * 124;  // 779.1
const ringProgress = document.getElementById('ring-progress');
const timeText = document.getElementById('time-text');
const roundText = document.getElementById('round-text');
const btnStart = document.getElementById('btn-start');
const btnSkip = document.getElementById('btn-skip');
const btnReset = document.getElementById('btn-reset');

function fmt(s) {
  const m = String(Math.floor(s / 60)).padStart(2, '0');
  const sec = String(s % 60).padStart(2, '0');
  return `${m}:${sec}`;
}

async function refreshTimer() {
  const st = await window.pywebview.api.timer_state();
  timeText.textContent = fmt(st.remaining_s);
  const frac = st.total_s > 0 ? st.remaining_s / st.total_s : 0;
  ringProgress.style.strokeDashoffset = String(RING_C * (1 - frac));
  document.querySelectorAll('.mode-tab').forEach(b =>
    b.classList.toggle('active', b.dataset.mode === st.mode));
  btnStart.textContent = st.running ? '暂停' : '开始';
  roundText.textContent = `已完成 ${st.completed_focuses} 轮`;
}

btnStart.addEventListener('click', async () => {
  const st = await window.pywebview.api.timer_state();
  if (st.running) await window.pywebview.api.timer_pause();
  else await window.pywebview.api.timer_start();
  refreshTimer();
});
btnSkip.addEventListener('click', async () => { await window.pywebview.api.timer_skip(); refreshTimer(); });
btnReset.addEventListener('click', async () => { await window.pywebview.api.timer_reset(); refreshTimer(); });

// 完成回调（Task 7 由 Python 触发）
window.onTimerCompleted = async (evt) => {
  if (evt.type === 'focus_completed') {
    const data = await window.pywebview.api.get_data();
    document.getElementById('badge-today').textContent = `今日 ${(data.stats[new Date().toISOString().slice(0,10)] || 0)} 🍅`;
  }
  await refreshTimer();
  // 自动开始下一段（设置项，Task 7 接入）
  const data = await window.pywebview.api.get_data();
  if (data.settings.autoStartNext) await window.pywebview.api.timer_start();
  refreshTimer();
};

setInterval(refreshTimer, 500);
```

- [ ] **Step 4: 运行冒烟**

Run: `python main.py`
Expected: 点击「开始」倒计时递减、圆环减少；「暂停」冻结；「跳过」「重置」工作；模式标签随 mode 高亮。需观察 500ms 轮询无明显卡顿。

- [ ] **Step 5: 提交**

```bash
git add static/index.html static/style.css static/app.js
git commit -m "feat: 计时页完整交互（倒计时圆环/开始暂停/模式切换）"
```

---

### Task 5: 任务页 UI + 持久化

**Files:**
- Modify: `static/index.html`（填充 `#view-tasks`）
- Modify: `static/style.css`
- Modify: `static/app.js`

**Interfaces:**
- Consumes: `Api.get_data`（`tasks` 数组）、`Api.save_data`
- Produces: 前端 `renderTasks()` 渲染任务列表；任务项结构 `{id, title, estimated, done, pomodoros, createdAt}`

- [ ] **Step 1: 填充任务页 HTML**

```html
<!-- 替换 <section id="view-tasks"> -->
<section id="view-tasks" class="view">
  <div class="task-input">
    <input id="task-title" type="text" placeholder="添加一个任务…" maxlength="80">
    <input id="task-est" type="number" min="1" max="20" value="1" title="预计番茄数">
    <button id="btn-add-task" class="btn btn-primary">添加</button>
  </div>
  <ul id="task-list" class="task-list"></ul>
</section>
```

- [ ] **Step 2: 添加任务页样式**

```css
/* 追加 */
.task-input { display: flex; gap: 10px; margin-bottom: 16px; }
.task-input input[type=text] {
  flex: 1; border: 1px solid var(--bg-300); border-radius: 12px; padding: 10px 14px;
  background: var(--card); color: var(--text-100); font-size: 14px; outline: none;
}
.task-input input[type=number] { width: 64px; border: 1px solid var(--bg-300); border-radius: 12px; padding: 10px; background: var(--card); color: var(--text-100); }
.task-list { list-style: none; display: flex; flex-direction: column; gap: 10px; }
.task-item {
  display: flex; align-items: center; gap: 12px;
  background: var(--card); border-radius: 14px; padding: 12px 16px; box-shadow: var(--shadow);
}
.task-item.done .task-title { text-decoration: line-through; opacity: .55; }
.task-check { width: 22px; height: 22px; border-radius: 50%; border: 2px solid var(--bg-300); cursor: pointer; flex-shrink: 0; }
.task-item.done .task-check { background: var(--primary-100); border-color: var(--primary-100); }
.task-title { flex: 1; font-size: 14px; }
.task-meta { font-size: 12px; color: var(--text-200); opacity: .8; }
.task-del { border: none; background: transparent; color: var(--text-200); cursor: pointer; font-size: 15px; opacity: .5; }
.task-del:hover { opacity: 1; color: var(--primary-300); }
```

- [ ] **Step 3: 实现任务页 JS（CRUD + 持久化）**

```javascript
// 追加到 app.js
const taskList = document.getElementById('task-list');
const taskTitle = document.getElementById('task-title');
const taskEst = document.getElementById('task-est');

function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }

async function saveTasks(tasks) {
  const data = await window.pywebview.api.get_data();
  data.tasks = tasks;
  await window.pywebview.api.save_data(data);
  renderTasks();
}

async function renderTasks() {
  const data = await window.pywebview.api.get_data();
  taskList.innerHTML = '';
  data.tasks.forEach(t => {
    const li = document.createElement('li');
    li.className = 'task-item' + (t.done ? ' done' : '');
    const check = document.createElement('div');
    check.className = 'task-check';
    check.addEventListener('click', async () => {
      t.done = !t.done;
      await saveTasks(data.tasks);
    });
    const title = document.createElement('span');
    title.className = 'task-title';
    title.textContent = t.title;
    const meta = document.createElement('span');
    meta.className = 'task-meta';
    meta.textContent = `🍅 ${t.pomodoros}/${t.estimated || '∞'}`;
    const del = document.createElement('button');
    del.className = 'task-del';
    del.textContent = '✕';
    del.addEventListener('click', async () => {
      await saveTasks(data.tasks.filter(x => x.id !== t.id));
    });
    li.append(check, title, meta, del);
    taskList.appendChild(li);
  });
}

document.getElementById('btn-add-task').addEventListener('click', async () => {
  const title = taskTitle.value.trim();
  if (!title) return;
  const data = await window.pywebview.api.get_data();
  data.tasks.unshift({
    id: uid(), title, estimated: Number(taskEst.value) || 1,
    done: false, pomodoros: 0, createdAt: new Date().toISOString().slice(0, 10),
  });
  await window.pywebview.api.save_data(data);
  taskTitle.value = '';
  renderTasks();
});
renderTasks();
```

- [ ] **Step 4: 运行冒烟**

Run: `python main.py`
Expected: 添加/勾选/删除任务均即时生效；重启应用后任务仍在（持久化到 data/data.json，可检查文件内容）。

- [ ] **Step 5: 提交**

```bash
git add static/index.html static/style.css static/app.js
git commit -m "feat: 任务页 CRUD 与持久化"
```

---

### Task 6: 统计页 UI + 折线图

**Files:**
- Modify: `static/index.html`（填充 `#view-stats`）
- Modify: `static/style.css`
- Modify: `static/app.js`（`renderStats` 全局函数，供视图切换调用）

**Interfaces:**
- Consumes: `Api.get_data`（`stats`、`totalPomodoros`、`streak`、`settings.weeklyGoal`）
- Produces: `window.renderStats()`（视图 tab 切到「统计」时由 app.js 调用）

- [ ] **Step 1: 填充统计页 HTML**

```html
<!-- 替换 <section id="view-stats"> -->
<section id="view-stats" class="view">
  <div class="stat-grid">
    <div class="stat-card"><div class="stat-value" id="st-today">0</div><div class="stat-key">今日番茄</div></div>
    <div class="stat-card"><div class="stat-value" id="st-week">0</div><div class="stat-key">本周累计</div></div>
    <div class="stat-card"><div class="stat-value" id="st-total">0</div><div class="stat-key">累计番茄</div></div>
    <div class="stat-card"><div class="stat-value" id="st-streak">0</div><div class="stat-key">连续专注(天)</div></div>
  </div>
  <div class="chart-card">
    <h3>近 7 天专注趋势</h3>
    <svg id="line-chart" viewBox="0 0 600 220" width="100%" style="display:block;"></svg>
  </div>
  <div class="chart-foot">
    <span id="st-goal">本周完成度 0%</span>
    <span id="st-wow">较上周 —</span>
  </div>
</section>
```

- [ ] **Step 2: 添加统计页样式**

```css
/* 追加 */
.stat-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }
.stat-card { background: var(--card); border-radius: 14px; padding: 16px; text-align: center; box-shadow: var(--shadow); }
.stat-value { font-size: 28px; font-weight: 600; color: var(--primary-300); font-variant-numeric: tabular-nums; }
[data-theme="dark"] .stat-value { color: var(--accent-200); }
.stat-key { font-size: 12px; color: var(--text-200); margin-top: 4px; }
.chart-card { background: var(--card); border-radius: 14px; padding: 18px; box-shadow: var(--shadow); }
.chart-card h3 { font-size: 15px; margin-bottom: 10px; }
.chart-foot { display: flex; justify-content: space-between; font-size: 13px; color: var(--text-200); padding: 12px 4px 0; }
```

- [ ] **Step 3: 实现统计页 JS（数据聚合 + SVG 折线图）**

```javascript
// 追加到 app.js —— 全局函数，视图切换时调用
window.renderStats = async () => {
  const data = await window.pywebview.api.get_data();
  const stats = data.stats || {};
  const now = new Date();
  const iso = d => d.toISOString().slice(0, 10);
  const today = iso(now);

  // 本周一（周一起算）
  const monday = new Date(now); monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
  const mondayIso = iso(monday);
  let weekCount = 0;
  for (const [k, v] of Object.entries(stats)) { if (k >= mondayIso && k <= today) weekCount += v; }

  document.getElementById('st-today').textContent = stats[today] || 0;
  document.getElementById('st-week').textContent = weekCount;
  document.getElementById('st-total').textContent = data.totalPomodoros || 0;
  document.getElementById('st-streak').textContent = data.streak || 0;

  // 近 7 天
  const days = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date(now); d.setDate(now.getDate() - i); days.push(iso(d));
  }
  const values = days.map(k => stats[k] || 0);

  // 完成度与较上周
  const goal = data.settings.weeklyGoal || 1;
  document.getElementById('st-goal').textContent =
    `本周完成度 ${Math.min(100, Math.round(100 * weekCount / goal))}%（目标 ${goal}）`;
  const lastMonday = new Date(monday); lastMonday.setDate(monday.getDate() - 7);
  const lastMondayIso = iso(lastMonday);
  let lastWeek = 0;
  for (const [k, v] of Object.entries(stats)) { if (k >= lastMondayIso && k < mondayIso) lastWeek += v; }
  const delta = lastWeek > 0 ? Math.round(100 * (weekCount - lastWeek) / lastWeek) : 0;
  document.getElementById('st-wow').textContent =
    lastWeek > 0 ? `较上周 ${delta >= 0 ? '↑' : '↓'} ${Math.abs(delta)}%` : '较上周 —';

  // 折线图（SVG，面积渐变 + 数据点 + 值标签）
  const svg = document.getElementById('line-chart');
  const W = 600, H = 220, PAD = 30;
  const maxV = Math.max(1, ...values);
  const pts = values.map((v, i) => {
    const x = PAD + i * ((W - 2 * PAD) / (values.length - 1));
    const y = H - PAD - (v / maxV) * (H - 2 * PAD);
    return [x, y];
  });
  const line = pts.map(p => p.join(',')).join(' ');
  const area = `M${pts[0][0]},${H - PAD} L` + pts.map(p => p.join(',')).join(' L') + ` L${pts[pts.length - 1][0]},${H - PAD} Z`;
  const color = getComputedStyle(document.documentElement).getPropertyValue('--primary-100').trim();
  const grid = [0.25, 0.5, 0.75, 1].map(f => {
    const y = H - PAD - f * (H - 2 * PAD);
    return `<line x1="${PAD}" y1="${y}" x2="${W - PAD}" y2="${y}" stroke="var(--bg-300)" stroke-width="1" opacity=".5"/>`;
  }).join('');
  const dots = pts.map(([x, y], i) =>
    `<circle cx="${x}" cy="${y}" r="5" fill="var(--card)" stroke="${color}" stroke-width="2.5"/>
     <text x="${x}" y="${y - 10}" text-anchor="middle" font-size="12" fill="var(--text-200)">${values[i]}</text>`).join('');
  const labels = days.map((d, i) => {
    const x = pts[i][0];
    return `<text x="${x}" y="${H - 8}" text-anchor="middle" font-size="11" fill="var(--text-200)" opacity=".7">${d.slice(5)}</text>`;
  }).join('');
  svg.innerHTML = `
    <defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="${color}" stop-opacity=".30"/>
      <stop offset="100%" stop-color="${color}" stop-opacity=".02"/>
    </linearGradient></defs>
    ${grid}
    <path d="${area}" fill="url(#lg)"/>
    <polyline points="${line}" fill="none" stroke="${color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>
    ${dots}${labels}`;
};
```

- [ ] **Step 4: 运行冒烟**

Run: `python main.py`，切到「统计」tab
Expected: 4 个数据卡正确；折线图含渐变面积、数据点、数值标签、日期轴；完成度与较上周计算正确。可先手工改 `data/data.json` 里 stats 填入几天的数据验证图表。

- [ ] **Step 5: 提交**

```bash
git add static/index.html static/style.css static/app.js
git commit -m "feat: 统计页数据卡与 7 天折线趋势图"
```

---

### Task 7: 设置页 + 通知与提示音

**Files:**
- Create: `tools/gen_chime.py`（生成 `static/chime.wav`）
- Modify: `static/index.html`（填充 `#view-settings`）
- Modify: `static/style.css`
- Modify: `static/app.js`（设置加载/保存、通知、声音播放）
- Modify: `main.py`（完成监听线程、自定义声音文件选择、完成回调推送、应用内通知弹窗支撑）

**Interfaces:**
- Consumes: `Api.get_data/save_data`、`engine.advance_on_complete/remaining_s`、`storage.record_pomodoro`
- Produces:
  - `Api.choose_sound() -> str | None`（文件对话框返回路径）
  - `Api.notify(title: str, body: str) -> dict`（JS 经 `window.pywebview.api.notify` 请求，Python 回调两窗口 `onNotify`）
  - `main.py` 内 `_completion_loop(start_ms)`：守护线程，到截止时刻调用 `_handle_complete()`
  - `_handle_complete()`：`advance_on_complete` 推进、focus 完成时 `record_pomodoro` 并 `save_data`、向主/迷你窗 `evaluate_js("window.onTimerCompleted(...)")`

- [ ] **Step 1: 生成内置提示音 chime.wav**

```python
# tools/gen_chime.py —— 生成一个柔和的两音提示音（880Hz → 1320Hz，带淡入淡出）
import math
import struct
import wave
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "chime.wav"
SR = 44100
DUR = 0.9


samples = []
# 音符1：880Hz 0.45s
samples += [0.45 * math.sin(2 * math.pi * 880 * (n / SR)) for n in range(int(0.45 * SR))]
# 音符2：1320Hz 0.35s（延迟 0.45s）
samples += [0.45 * math.sin(2 * math.pi * 1320 * (n / SR)) for n in range(int(0.35 * SR))]
# 淡出到末尾
total = len(samples)
samples = [s * min(1, (total - i) / (0.06 * SR)) for i, s in enumerate(samples)]

with wave.open(str(OUT), "w") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32767)) for s in samples))

print(f"生成 {OUT}")
```

Run: `python tools/gen_chime.py`，然后用播放器试听确认柔和不刺耳。

- [ ] **Step 2: 填充设置页 HTML**

```html
<!-- 替换 <section id="view-settings"> -->
<section id="view-settings" class="view">
  <div class="settings-group">
    <h3>计时</h3>
    <label>专注 <input type="number" id="set-focus" min="1" max="120"> 分钟</label>
    <label>短休 <input type="number" id="set-short" min="1" max="60"> 分钟</label>
    <label>长休 <input type="number" id="set-long" min="1" max="90"> 分钟</label>
    <label>每 <input type="number" id="set-cycles" min="1" max="8"> 轮专注后长休</label>
  </div>
  <div class="settings-group">
    <h3>目标与提醒</h3>
    <label>每周目标 <input type="number" id="set-goal" min="1" max="200"> 个番茄</label>
    <label><input type="checkbox" id="set-sound"> 到点播放提示音</label>
    <label><input type="checkbox" id="set-auto"> 自动开始下一段</label>
    <div class="sound-row">
      <span>自定义提示音</span>
      <button id="btn-choose-sound" class="btn">选择…</button>
      <button id="btn-play-sound" class="btn">试听</button>
      <span id="sound-name" class="sound-name">内置 chime.wav</span>
    </div>
  </div>
  <div class="settings-group">
    <h3>主题</h3>
    <label>主题
      <select id="set-theme">
        <option value="auto">跟随系统</option>
        <option value="light">浅色</option>
        <option value="dark">深色</option>
      </select>
    </label>
  </div>
  <button id="btn-save-settings" class="btn btn-primary">保存设置</button>
</section>
```

- [ ] **Step 3: 添加设置页样式**

```css
/* 追加 */
.settings-group { background: var(--card); border-radius: 14px; padding: 16px 18px; margin-bottom: 14px; box-shadow: var(--shadow); }
.settings-group h3 { font-size: 14px; margin-bottom: 12px; color: var(--primary-300); }
[data-theme="dark"] .settings-group h3 { color: var(--accent-200); }
.settings-group label { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; font-size: 14px; }
.settings-group input[type=number] { width: 70px; border: 1px solid var(--bg-300); border-radius: 10px; padding: 7px; background: var(--chip-bg); color: var(--text-100); }
.settings-group input[type=checkbox] { width: 18px; height: 18px; accent-color: var(--primary-100); }
.settings-group select { border: 1px solid var(--bg-300); border-radius: 10px; padding: 7px; background: var(--chip-bg); color: var(--text-100); }
.sound-row { display: flex; align-items: center; gap: 10px; font-size: 14px; margin-top: 4px; }
.sound-name { font-size: 12px; color: var(--text-200); opacity: .8; }
```

- [ ] **Step 4: 实现设置 JS + 通知 + 声音播放**

```javascript
// 追加到 app.js
async function loadSettingsIntoForm() {
  const data = await window.pywebview.api.get_data();
  const s = data.settings;
  document.getElementById('set-focus').value = s.focus;
  document.getElementById('set-short').value = s.short;
  document.getElementById('set-long').value = s.long;
  document.getElementById('set-cycles').value = s.cycles;
  document.getElementById('set-goal').value = s.weeklyGoal;
  document.getElementById('set-sound').checked = !!s.sound;
  document.getElementById('set-auto').checked = !!s.autoStartNext;
  document.getElementById('set-theme').value = s.theme || 'auto';
  document.getElementById('sound-name').textContent = s.customSoundPath || '内置 chime.wav';
}

document.getElementById('btn-save-settings').addEventListener('click', async () => {
  const data = await window.pywebview.api.get_data();
  const s = data.settings;
  s.focus = Number(document.getElementById('set-focus').value) || 25;
  s.short = Number(document.getElementById('set-short').value) || 5;
  s.long = Number(document.getElementById('set-long').value) || 15;
  s.cycles = Number(document.getElementById('set-cycles').value) || 4;
  s.weeklyGoal = Number(document.getElementById('set-goal').value) || 35;
  s.sound = document.getElementById('set-sound').checked;
  s.autoStartNext = document.getElementById('set-auto').checked;
  s.theme = document.getElementById('set-theme').value;
  data.settings = s;
  await window.pywebview.api.save_data(data);
  // 通知 Python 使用新设置（重置计时引擎基于新时长的状态）
  await window.pywebview.api.apply_settings();
  applyTheme(s.theme);
});

// 声音播放：自定义路径优先，否则内置 chime.wav
window.playChime = async () => {
  const data = await window.pywebview.api.get_data();
  if (!data.settings.sound) return;
  const src = data.settings.customSoundPath || 'chime.wav';
  try {
    const a = new Audio('file:///' + src.replace(/\\/g, '/'));
    a.play();
  } catch { /* 静默 */ }
};
document.getElementById('btn-play-sound').addEventListener('click', () => playChime());
document.getElementById('btn-choose-sound').addEventListener('click', async () => {
  const p = await window.pywebview.api.choose_sound();
  if (p) {
    const data = await window.pywebview.api.get_data();
    data.settings.customSoundPath = p;
    await window.pywebview.api.save_data(data);
    document.getElementById('sound-name').textContent = p;
  }
});

// 系统通知（best-effort），失败回退应用内弹窗
window.systemNotify = async (title, body) => {
  try {
    if ('Notification' in window && Notification.permission === 'granted') {
      new Notification(title, { body });
      return;
    }
  } catch { /* fall through */ }
  const box = document.createElement('div');
  box.className = 'toast';
  box.innerHTML = `<strong>${title}</strong> ${body}`;
  document.body.appendChild(box);
  setTimeout(() => box.remove(), 4000);
};

window.onTimerCompleted = async (evt) => {
  if (evt.type === 'focus_completed') {
    await systemNotify('🍅 专注完成', `已完成 ${evt.completed_focuses} 轮，休息一下吧`);
    await playChime();
    const data = await window.pywebview.api.get_data();
    const today = new Date().toISOString().slice(0, 10);
    document.getElementById('badge-today').textContent = `今日 ${data.stats[today] || 0} 🍅`;
  } else {
    await systemNotify('🌿 休息结束', '开始下一轮专注吧');
    await playChime();
  }
  await refreshTimer();
  const data = await window.pywebview.api.get_data();
  if (data.settings.autoStartNext) await window.pywebview.api.timer_start();
  refreshTimer();
};
loadSettingsIntoForm();
```

- [ ] **Step 5: 修改 main.py（完成监听 + 声音选择 + 设置重载 + 弹窗 CSS）**

```python
# main.py —— 在 Api 类内新增/修改以下方法（其余保留）

import threading
import datetime as dt

class Api:
    def __init__(self):
        self._data = storage.load_data()
        self._settings = self._data["settings"]
        self._timer = engine.new_timer("focus", self._settings)
        self._windows = {"main": None, "mini": None}
        self._settings_dirty = False  # 供 apply_settings 判断

    def apply_settings(self):
        """前端保存设置后调用：重载设置并基于新时长重建计时状态。"""
        self._settings = self._data.get("settings", {})
        self._timer = engine.new_timer(self._timer["mode"], self._settings)
        return {"ok": True}

    def choose_sound(self):
        w = self._windows["main"]
        if w is None:
            return None
        result = w.create_file_dialog(
            webview.OPEN_DIALOG,
            file_types=("音频文件 (*.wav;*.mp3)", "所有文件 (*.*)"),
        )
        return result[0] if isinstance(result, tuple) and result else (result if isinstance(result, str) else None)

    # ---- 完成监听 ----
    def _spawn_completion_loop(self):
        if not self._timer["running"]:
            return
        thread = threading.Thread(target=self._completion_loop, daemon=True)
        thread.start()

    def _completion_loop(self):
        while True:
            t = self._timer
            now = int(time.time() * 1000)
            if not t["running"]:
                return
            if now >= t["end_time_ms"]:
                self._handle_complete()
                return
            time.sleep(0.2)

    def _handle_complete(self):
        self._timer, event = engine.advance_on_complete(self._timer, self._settings)
        if event["type"] == "focus_completed":
            today = dt.date.today().isoformat()
            self._data = storage.record_pomodoro(self._data, today)
            storage.save_data(self._data)
        # 通知两个窗口
        payload = "window.onTimerCompleted(" + json.dumps(event) + ")"
        for key in ("main", "mini"):
            w = self._windows.get(key)
            if w is not None:
                try:
                    w.evaluate_js(payload)
                except Exception:
                    pass
        # 若开启自动开始，后端直接续跑
        if self._settings.get("autoStartNext"):
            self.timer_start()
            self._spawn_completion_loop()
```

`main.py` 中 `timer_start` 末尾追加一行 `self._spawn_completion_loop()`。并在 `main.py` 顶部补 `import json`。`webview.start(debug=True)` 保持。

- [ ] **Step 6: 追加 toast 样式并冒烟**

```css
/* 追加到 style.css */
.toast {
  position: fixed; bottom: 22px; left: 50%; transform: translateX(-50%);
  background: var(--card); color: var(--text-100); border: 1px solid var(--bg-300);
  border-left: 4px solid var(--primary-100); border-radius: 12px;
  padding: 12px 18px; font-size: 14px; box-shadow: var(--shadow); z-index: 99;
}
```

Run: `python main.py`，设置里把专注时长临时改为 1 分钟，跑完一个番茄：Expected — 弹出 toast/通知、播放提示音、今日番茄 +1、data/data.json 的 stats 增加、自动进入短休。

- [ ] **Step 7: 提交**

```bash
git add main.py static/index.html static/style.css static/app.js tools/gen_chime.py static/chime.wav
git commit -m "feat: 设置页、完成监听线程、系统通知与应用内弹窗、内置提示音与自定义提示音"
```

---

### Task 8: 系统集成（托盘 + 置顶 + 迷你窗）

**Files:**
- Create: `tools/gen_icon.py`（生成 `assets/tray.png`、`assets/app.ico`）
- Create: `static/mini.html`
- Create: `static/mini.css`
- Create: `static/mini.js`
- Modify: `main.py`（托盘菜单、置顶、迷你窗创建与同步、退出流程）
- Modify: `static/index.html`（置顶按钮点击 handler 无需改 HTML，app.js 接线）

**Interfaces:**
- Consumes: 现有 `Api` 计时命令；`window.onTimerCompleted`（mini.html 同样暴露，接收 Python 推送）
- Produces:
  - `Api.toggle_on_top() -> bool`、`Api.show_main_window()`、`Api.open_mini()`、`Api.quit_app()`
  - 托盘：显示/隐藏、开始/暂停、迷你模式、退出
  - `static/mini.html` 每 300ms 轮询 `timer_state()` 渲染小圆环

- [ ] **Step 1: 生成托盘/应用图标（纯 Python 写 PNG + ICO）**

```python
# tools/gen_icon.py —— 纯标准库生成番茄图标（PNG + ICO）
import struct
import zlib
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
ASSETS.mkdir(exist_ok=True)
SIZE = 256

# 简单番茄：红圆 + 绿蒂，抗锯齿用 4x 超采样
def px(x, y):
    # 归一化到 [-1,1]
    nx = (x / SIZE) * 2 - 1
    ny = (y / SIZE) * 2 - 1
    r = (nx) ** 2 + (ny + 0.12) ** 2
    if r < 0.62 ** 2:
        return (255, 127, 80)  # primary-100 珊瑚橙
    # 蒂
    if (nx - 0.0) ** 2 + (ny - 0.55) ** 2 < 0.16 ** 2:
        return (139, 69, 19)   # accent-100
    return (0, 0, 0, 0)        # 透明


rows = b""
for y in range(SIZE):
    row = bytearray([0])  # filter none
    for x in range(SIZE):
        c = px(x + 0.5, y + 0.5)
        row += bytes(c[:4] if len(c) == 4 else (c[0], c[1], c[2], 255))
    rows += bytes(row)


def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


png = (b"\x89PNG\r\n\x1a\n"
       + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(rows))
       + chunk(b"IEND", b""))
(ASSETS / "tray.png").write_bytes(png)

# ICO（内含 256 PNG）
ico = (struct.pack("<HHH", 0, 1, 1)
       + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22)
       + png)
(ASSETS / "app.ico").write_bytes(ico)
print("已生成 assets/tray.png 与 assets/app.ico")
```

Run: `python tools/gen_icon.py`，打开 assets/tray.png 确认是一个可辨识的珊瑚橙番茄图形（简单图形即可，不必精美）。

- [ ] **Step 2: 写迷你窗 HTML/CSS/JS**

```html
<!-- static/mini.html -->
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <link rel="stylesheet" href="mini.css">
</head>
<body>
  <div class="mini">
    <div class="mini-ring">
      <svg viewBox="0 0 120 120" width="120" height="120">
        <circle cx="60" cy="60" r="52" fill="none" stroke="var(--ring-track)" stroke-width="7"/>
        <circle id="m-progress" cx="60" cy="60" r="52" fill="none" stroke="var(--primary-100)"
          stroke-width="7" stroke-linecap="round" transform="rotate(-90 60 60)"
          stroke-dasharray="326.7" stroke-dashoffset="0"/>
      </svg>
      <div class="m-center">
        <div id="m-time" class="m-time">25:00</div>
        <div id="m-mode" class="m-mode">专注</div>
      </div>
    </div>
    <div class="m-btns">
      <button id="m-toggle" class="m-btn primary">开始</button>
      <button id="m-restore" class="m-btn">恢复</button>
    </div>
  </div>
  <script src="mini.js"></script>
</body>
</html>
```

```css
/* static/mini.css */
:root {
  --primary-100:#FF7F50; --ring-track:#ede4d3; --bg-100:#F7EEDD;
  --text-100:#000000; --text-200:#2c2c2c;
}
[data-theme="dark"] {
  --ring-track:#4A3E30; --bg-100:#2A2118; --text-100:#F7EEDD; --text-200:#c4bcab;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: var(--bg-100); font-family: "Segoe UI", "Microsoft YaHei", sans-serif; }
.mini { padding: 14px 12px 12px; display: flex; flex-direction: column; align-items: center; gap: 10px; }
.mini-ring { position: relative; width: 120px; height: 120px; }
.mini-ring svg { display: block; }
.m-center { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; }
.m-time { font-size: 24px; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--text-100); }
.m-mode { font-size: 11px; color: var(--text-200); opacity: .8; }
.m-btns { display: flex; gap: 8px; }
.m-btn { border: 1px solid var(--ring-track); background: transparent; color: var(--text-200); padding: 6px 14px; border-radius: 16px; font-size: 12px; cursor: pointer; }
.m-btn.primary { background: var(--primary-100); border-color: var(--primary-100); color: #fff; }
```

```javascript
// static/mini.js
const mTime = document.getElementById('m-time');
const mMode = document.getElementById('m-mode');
const mProg = document.getElementById('m-progress');
const mToggle = document.getElementById('m-toggle');
const RING_C = 2 * Math.PI * 52;

function fmt(s) {
  const m = String(Math.floor(s / 60)).padStart(2, '0');
  const sec = String(s % 60).padStart(2, '0');
  return `${m}:${sec}`;
}
const MODE_CN = { focus: '专注', short: '短休', long: '长休' };

async function refresh() {
  const st = await window.pywebview.api.timer_state();
  mTime.textContent = fmt(st.remaining_s);
  mMode.textContent = MODE_CN[st.mode];
  const frac = st.total_s > 0 ? st.remaining_s / st.total_s : 0;
  mProg.style.strokeDashoffset = String(RING_C * (1 - frac));
  mToggle.textContent = st.running ? '暂停' : '开始';
  document.documentElement.setAttribute('data-theme',
    document.documentElement.getAttribute('data-theme') || 'light');
}
mToggle.addEventListener('click', async () => {
  const st = await window.pywebview.api.timer_state();
  if (st.running) await window.pywebview.api.timer_pause();
  else await window.pywebview.api.timer_start();
  refresh();
});
document.getElementById('m-restore').addEventListener('click', () => window.pywebview.api.show_main_window());
setInterval(refresh, 300);
// 完成事件由 Python 推送
window.onTimerCompleted = () => { refresh(); };
refresh();
```

- [ ] **Step 3: 修改 main.py（置顶 + 托盘 + 迷你窗 + 退出）**

```python
# main.py —— 新增方法到 Api，并重写 main()

import webview
import webview.menu as wm

def _now_ms():
    return int(time.time() * 1000)

class Api:
    # ...（保留既有方法）新增：
    def toggle_on_top(self):
        w = self._windows["main"]
        if w is None:
            return False
        w.on_top = not getattr(w, "on_top", False)
        return w.on_top

    def open_mini(self):
        if self._windows.get("mini") is not None:
            self._windows["mini"].show()
            return {"ok": True}
        mini = webview.create_window(
            "番茄钟·迷你", str(BASE_DIR / "static" / "mini.html"),
            width=200, height=240, frameless=True, on_top=True, resizable=False,
            js_api=self, background_color="#F7EEDD",
        )
        self._windows["mini"] = mini
        return {"ok": True}

    def show_main_window(self):
        w = self._windows["main"]
        if w is not None:
            w.show()
        mini = self._windows.get("mini")
        if mini is not None:
            mini.destroy()
            self._windows["mini"] = None
        return {"ok": True}

    def quit_app(self):
        self._quitting = True
        for w in self._windows.values():
            if w is not None:
                try:
                    w.destroy()
                except Exception:
                    pass
        return {"ok": True}


def main():
    api = Api()
    api._quitting = False

    window = webview.create_window(
        "番茄钟", INDEX_URL,
        width=760, height=640, min_size=(520, 420),
        js_api=api, background_color="#F7EEDD",
    )
    api._windows["main"] = window

    def on_closing():
        if api._quitting:
            return True
        window.hide()
        return False

    window.events.closing += on_closing

    tray_menu = [
        wm.MenuAction("显示/隐藏", lambda: window.show() if not window.visible else window.hide()),
        wm.MenuAction("开始/暂停", lambda: (api.timer_pause() if api._timer["running"] else api.timer_start())),
        wm.MenuAction("迷你模式", lambda: api.open_mini()),
        wm.MenuSeparator(),
        wm.MenuAction("退出", lambda: api.quit_app()),
    ]

    webview.start(
        debug=True,
        icon=str(BASE_DIR / "assets" / "tray.png"),
        menu=tray_menu,
    )
```

> 注：托盘 API 在不同 pywebview 版本细节可能不同（`menu`/`icon` 参数、`window.visible`）。若托盘未出现或菜单不生效，先查已装版本：`python -c "import webview, inspect; print(webview.__version__)"`，再按该版本文档调整。`window.on_top` 若不可赋值，改为 `window.set_on_top(bool)`（若有）。

- [ ] **Step 4: 运行冒烟**

Run: `python main.py`
Expected: 关闭窗口 → 隐藏到托盘（进程不退出）；托盘菜单可显示/隐藏、开始/暂停、开迷你窗、退出；点 📌 置顶生效；迷你窗小圆环倒计时与主窗同步；迷你窗「恢复」关闭迷你窗并显示主窗。

- [ ] **Step 5: 提交**

```bash
git add main.py static/mini.html static/mini.css static/mini.js tools/gen_icon.py assets/
git commit -m "feat: 系统集成（托盘常驻/窗口置顶/迷你窗同步/退出流程）"
```

---

### Task 9: PyInstaller 打包为 .exe

**Files:**
- Create: `build.spec`
- Modify: `main.py`（打包后数据目录/图标路径兼容，已含 `sys.frozen` 逻辑）

**Interfaces:**
- 无新接口。产出可分发 `dist/TomatoClock.exe`。

- [ ] **Step 1: 写 build.spec**

```python
# build.spec
# -*- mode: python ; coding: utf-8 -*-
import os

from PyInstaller.utils.hooks import collect_data_files

datas = [
    ("static/index.html", "static"),
    ("static/style.css", "static"),
    ("static/app.js", "static"),
    ("static/mini.html", "static"),
    ("static/mini.css", "static"),
    ("static/mini.js", "static"),
    ("static/chime.wav", "static"),
    ("assets/tray.png", "assets"),
    ("assets/app.ico", "assets"),
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=["webview.platforms.winforms", "webview.platforms.edgechromium"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TomatoClock",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon="assets/app.ico",
)
```

- [ ] **Step 2: 安装 PyInstaller 并构建**

Run:
```bash
python -m pip install pyinstaller
python -m PyInstaller build.spec --noconfirm
```
Expected: `dist/TomatoClock.exe` 生成。

- [ ] **Step 3: 注册 AppUserModelID 以便系统通知 toast（best-effort）**

在 `main.py` 的 `main()` 最前面加一段（PowerShell 或 winreg）设置 AUMID，Windows 通知需要 AUMID 才能以桌面应用身份弹 toast：

```python
def _set_app_id():
    """尽力注册 AppUserModelID，使 WebView2 通知能以应用身份弹 toast。失败静默。"""
    try:
        import winreg
        from pathlib import Path
        import sys
        if getattr(sys, "frozen", False):
            exe = Path(sys.executable)
            key_path = r"Software\Microsoft\Windows\CurrentVersion\App Paths"  # 简化示例
            # 实际做法：创建带 AppUserModelID 的快捷方式，或用 powershell 注册。此处保留占位并记录日志。
            print("AUMID registration not implemented; notifications may fall back to in-app toast.")
    except Exception:
        pass
```

> **注意**：toast 通知在 exe 环境是否可见取决于 WebView2 的 AUMID 配置，跨环境差异大。规范已定义兜底：应用内 toast + 提示音，二者必现。系统级 toast 属于 best-effort，不阻塞交付。

- [ ] **Step 4: exe 冒烟**

Run: 双击 `dist/TomatoClock.exe`
Expected: 启动正常；数据文件生成在 **exe 同目录** `data/data.json`；任务/统计可用；托盘图标出现；关闭窗口隐藏到托盘。

- [ ] **Step 5: 提交**

```bash
git add build.spec
git commit -m "chore: 添加 PyInstaller 打包配置 build.spec"
```

---

### Task 10: 完整冒烟测试清单

**Files:** 无代码改动；产出 `docs/superpowers/plans/2026-08-01-tomato-clock-smoke.md`（或直接在下方清单逐项手测）

**Interfaces:** 无

- [ ] **Step 1: 源码运行全功能冒烟**

Run: `python main.py`，逐项核对：

- 计时准确：把专注时长临时设为 1 分钟，跑完一个完整番茄，对照系统时间误差 < 2 秒
- 模式自动循环：专注完成 → 短休；第 4 个专注 → 长休；休息完成 → 专注
- 通知 + 声音：专注/休息结束均有提示（应用内 toast 必现）+ 提示音播放
- 自定义提示音：设置页选择 wav/mp3，点「试听」能播放，到点使用该文件；删除文件后回退内置
- 深浅主题：◐ 三态切换、设置页选择、重启后记住
- 统计：跑完番茄后今日 +1；手工填 stats 数据验证折线图与完成度
- 任务：增删改勾、番茄数累加、重启持久化
- 置顶：📌 切换生效
- 迷你窗：计时与主窗同步、开始/暂停、恢复按钮
- 托盘：关闭窗口隐藏、菜单各项、双击恢复、退出真正结束进程

- [ ] **Step 2: 打包 exe 冒烟**

Run: 双击 `dist/TomatoClock.exe`
- 启动、数据写入 exe 同目录 data/
- 通知（应用内 toast 兜底）与提示音
- 托盘常驻、退出

- [ ] **Step 3: 记录并提交（若发现 bug，先在主流程修）

```bash
git add -A
git commit -m "docs: 番茄钟冒烟测试清单"
```

---

## Self-Review（由计划作者在交付前执行）

- 规范第 2 节配色 → Task 3 style.css 变量表逐项对应 ✓
- 规范第 3 节架构 → Task 1 storage / Task 2 engine / Task 3 main.py / Task 8 系统集成 ✓
- 规范第 4 节界面四视图 → Task 4 计时 / Task 5 任务 / Task 6 统计 / Task 7 设置 ✓
- 规范第 5 节系统集成五项 → Task 8 托盘、置顶、迷你窗；Task 7 通知与自定义提示音 ✓
- 规范第 6 节计时行为 → Task 2 截止时间算法与模式推进；Task 7 自动开始、完成监听 ✓
- 规范第 7 节数据模型 → Task 1 字段逐项；Task 5/7 读写 ✓
- 规范第 8 节错误处理 → Task 1 损坏兜底、Task 7 声音回退、通知兜底、Task 9 AUMID 说明 ✓
- 规范第 9 节打包 → Task 9 ✓
- 规范第 10 节测试 → Task 1/2 pytest 单测；Task 10 冒烟清单 ✓
- 数据存应用目录（用户最新要求）→ Task 1 `data_dir()` ✓
