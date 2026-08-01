# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置：产出单文件 dist/TomatoClock.exe
# 数据文件与源码树相对路径一致，frozen 后 __file__ 指向 _MEIPASS，
# 而 main.py 用 BASE_DIR = Path(__file__).resolve().parent 拼接 static/assets，
# 因此 datas 的目标目录（static/、assets/）即可直接命中。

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
    hiddenimports=[
        # pywebview 后端（winforms + EdgeChromium 供 WebView2）
        "webview.platforms.winforms",
        "webview.platforms.edgechromium",
        # pystray 托盘 Windows 后端
        "pystray._win32",
        # Pillow（托盘图标解码）常用隐式模块
        "PIL._tkinter_finder",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    module_collection_mode={},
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
    upx=True,  # 系统未装 UPX 时 PyInstaller 自动跳过并告警，不影响产物
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app.ico",
    version="version_info.txt",
)
