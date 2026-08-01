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
