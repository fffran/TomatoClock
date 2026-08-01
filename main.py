import json
import threading
import datetime as dt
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
        self._settings_dirty = False  # 供 apply_settings 判断

    def get_data(self):
        return self._data

    def save_data(self, payload):
        self._data = payload
        self._settings = self._data.get("settings", self._settings)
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
        self._spawn_completion_loop()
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

    # ---- 设置 ----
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
        t = self._timer
        # 同一计时器实例只挂一个监听线程，避免重复触发/重复记账
        if (getattr(self, "_monitored_timer", None) is t
                and getattr(self, "_completion_thread", None)
                and self._completion_thread.is_alive()):
            return
        self._monitored_timer = t
        self._completion_thread = threading.Thread(target=self._completion_loop, daemon=True)
        self._completion_thread.start()

    def _completion_loop(self):
        t = self._timer  # 捕获本次监听的目标计时器；start/pause/advance 均返回新对象
        while True:
            now = int(time.time() * 1000)
            if self._timer is not t or not t["running"]:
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
        # 若开启自动开始，后端直接续跑（timer_start 末尾会重新拉起完成监听）
        if self._settings.get("autoStartNext"):
            self.timer_start()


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
