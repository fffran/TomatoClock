import json
import threading
import datetime as dt
import time
from pathlib import Path

import webview
import pystray
from PIL import Image

import engine
import storage

# 跨线程（completion 线程 / bridge / tray）写 data.json 的互斥锁
_save_lock = threading.Lock()

BASE_DIR = Path(__file__).resolve().parent
INDEX_URL = str(BASE_DIR / "static" / "index.html")
MINI_URL = str(BASE_DIR / "static" / "mini.html")


class Api:
    def __init__(self):
        self._data = storage.load_data()
        self._settings = self._data["settings"]
        self._timer = engine.new_timer("focus", self._settings)
        self._windows = {"main": None, "mini": None}
        self._settings_dirty = False  # 供 apply_settings 判断
        self._quitting = False
        self._on_top = False  # 置顶状态（winforms 无 window.on_top 跨线程安全访问，自行跟踪）
        # pywebview 6.2.1 的 Window 没有 visible 属性（winforms 后端），自行跟踪主窗可见性
        self._main_visible = True

    def get_data(self):
        return self._data

    def save_data(self, payload):
        # 整个「替换 + 写盘」在锁内，避免与 completion 线程的记账写盘交错覆盖
        with _save_lock:
            self._data = payload
            self._settings = self._data.get("settings", self._settings)
            storage.save_data(self._data)
        return self._data

    def set_theme(self, theme):
        """持久化主题偏好（auto/light/dark）到 settings.theme。"""
        with _save_lock:
            self._data.setdefault("settings", {})["theme"] = theme
            storage.save_data(self._data)
        return {"ok": True}

    def read_sound(self, path):
        """把自定义提示音读成 data: URL 返回（WebView2 会拦截 file:// 子资源）。"""
        import base64
        import mimetypes
        try:
            data = Path(path).read_bytes()
        except (OSError, TypeError):
            return None
        mime = mimetypes.guess_type(path)[0] or "audio/wav"
        return "data:{};base64,{}".format(mime, base64.b64encode(data).decode("ascii"))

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
        s["theme"] = self._data.get("settings", {}).get("theme", "auto")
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

    # ---- 系统集成（Task 8）：置顶 / 迷你窗 / 退出 ----
    def toggle_on_top(self):
        w = self._windows["main"]
        if w is None:
            return False
        self._on_top = not getattr(self, "_on_top", False)
        form = getattr(w, "native", None)
        if form is not None:
            try:
                # winforms 的 set_on_top 会在桥线程直接写 TopMost，跨线程操作卡死 UI；
                # 用 Control.Invoke 把设置封送到 UI 线程执行
                from System import Action
                target = self._on_top
                def _apply():
                    form.TopMost = target
                form.Invoke(Action(_apply))
            except Exception:
                pass  # 极端情况下静默，切换标记仍生效
        return self._on_top

    def open_mini(self):
        if self._windows.get("mini") is not None:
            self._windows["mini"].show()
            return {"ok": True}
        mini = webview.create_window(
            "番茄钟·迷你", MINI_URL,
            width=200, height=240, frameless=True, on_top=True, resizable=False,
            js_api=self, background_color="#F7EEDD",
        )
        self._windows["mini"] = mini
        return {"ok": True}

    def show_main_window(self):
        w = self._windows["main"]
        if w is not None:
            w.show()
            self._main_visible = True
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
        self._completion_thread = threading.Thread(target=self._completion_loop, args=(t,), daemon=True)
        self._completion_thread.start()

    def _completion_loop(self, t):
        while True:
            now = int(time.time() * 1000)
            if self._timer is not t or not t["running"]:
                return
            if now >= t["end_time_ms"]:
                try:
                    self._handle_complete(t)
                except Exception:
                    pass  # 保存等异常不得阻断完成通知：忽略后照常返回
                return
            time.sleep(0.2)

    def _handle_complete(self, t):
        # 只处理本线程捕获的计时器实例；已被跳过/重置则直接忽略
        if self._timer is not t:
            return
        self._timer, event = engine.advance_on_complete(t, self._settings)
        if event["type"] == "focus_completed":
            today = dt.date.today().isoformat()
            # 记账 + 写盘整体在锁内，避免与用户保存的 self._data 交错产生丢失更新
            with _save_lock:
                self._data = storage.record_pomodoro(self._data, today)
                cid = self._data.get("currentTaskId")
                if cid:
                    for task in self._data.get("tasks", []):
                        if task.get("id") == cid:
                            task["pomodoros"] = task.get("pomodoros", 0) + 1
                            break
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

    def on_closing():
        if api._quitting:
            return True
        # 关闭主窗时隐藏到系统托盘（进程不退出，托盘可恢复）
        window.hide()
        api._main_visible = False
        return False

    window.events.closing += on_closing

    def toggle_visibility():
        # 自建可见性标志替代不存在的 window.visible
        if api._main_visible:
            window.hide()
            api._main_visible = False
        else:
            window.show()
            api._main_visible = True

    def make_tray():
        def toggle_tray_visibility(_icon, _item):
            toggle_visibility()

        def toggle_start_pause(_icon, _item):
            if api._timer["running"]:
                api.timer_pause()
            else:
                api.timer_start()

        def open_mini_tray(_icon, _item):
            api.open_mini()

        def quit_tray(icon, _item):
            api.quit_app()
            icon.stop()

        menu = pystray.Menu(
            pystray.MenuItem("显示/隐藏", toggle_tray_visibility, default=True),
            pystray.MenuItem("开始/暂停", toggle_start_pause),
            pystray.MenuItem("迷你模式", open_mini_tray),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", quit_tray),
        )
        img = Image.open(BASE_DIR / "assets" / "tray.png")
        return pystray.Icon("番茄钟", img, "番茄钟", menu)

    tray = make_tray()
    threading.Thread(target=tray.run, daemon=True).start()

    webview.start(debug=False)
    tray.stop()


if __name__ == "__main__":
    main()
