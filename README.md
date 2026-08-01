# 🍅 番茄钟 (TomatoClock)

一款 Windows 桌面番茄工作法（Pomodoro Technique）应用，支持专注计时、任务管理、数据统计与系统托盘常驻，界面简洁时尚、支持深浅主题。

## ✨ 功能特性

- **专注计时**：专注 / 短休 / 长休 三种模式，SVG 倒计时圆环实时进度，支持开始 / 暂停 / 跳过 / 重置；每完成 N 轮专注自动进入长休。
- **任务管理**：任务的增删、勾选完成、预计番茄数；点选任务行即可设为「当前任务」，专注完成自动累加该任务的番茄数。
- **数据统计**：今日 / 本周 / 累计番茄、连续专注天数；近 7 天专注趋势折线图、每周目标完成度、较上周环比。
- **系统集成**：
  - 系统托盘常驻，关闭主窗隐藏到托盘，可随时恢复；
  - 窗口置顶（📌 按钮）；
  - 无边框迷你窗，始终置顶、实时同步计时；
  - 到点系统通知 + 应用内弹窗，内置提示音并支持自定义提示音。
- **个性化设置**：专注 / 短休 / 长休时长、每轮循环数、每周目标、提示音开关、自动开始下一段、深浅主题（跟随系统 / 浅色 / 深色）。
- **数据安全**：数据以 JSON 原子写入（临时文件 + 替换），损坏时自动备份为 `.bak` 并重建，缺省字段自动补全，多线程写盘加锁防丢失。

## 🖥️ 技术栈

| 层次 | 技术 |
| --- | --- |
| 界面 | HTML / CSS / JavaScript（WebView2） |
| 应用壳 | [pywebview](https://github.com/r0x0r/pywebview) 6.2.1（winforms + EdgeChromium） |
| 系统托盘 | [pystray](https://github.com/moses-palmer/pystray) |
| 图标处理 | Pillow |
| 打包 | PyInstaller 单文件 exe |

计时引擎与数据层均在 Python 侧实现，前端通过 pywebview 的 JS-API 桥接调用。

## 📁 项目结构

```
TomatoClockClaudeCode/
├── main.py             # 应用入口：pywebview 窗口、JS-API 桥、系统集成（托盘/置顶/迷你窗）
├── engine.py           # 计时引擎：截止时间算法、模式推进、轮次循环
├── storage.py          # 数据层：原子读写、损坏兜底、番茄记账与连续天数
├── requirements.txt    # Python 依赖
├── build.spec          # PyInstaller 打包配置
├── version_info.txt    # exe 的 Windows 版本资源
├── static/             # 前端资源（index.html / app.js / style.css / 迷你窗 / chime.wav）
├── assets/             # 应用图标与托盘图标
├── tools/              # 资源生成脚本（gen_chime.py / gen_icon.py）
├── tests/              # 引擎与数据层单元测试
├── docs/               # 设计文档
└── data/               # 用户数据（data.json，不入库）
```

## 🚀 运行

### 源码运行

```bash
pip install -r requirements.txt
python main.py
```

### 打包为 exe

```bash
pyinstaller build.spec
```

产物为 `dist/TomatoClock.exe`，双击即可运行。

## 💾 数据存储

用户数据（设置、任务、统计）保存在**应用所在目录**的 `data/data.json`：

- 源码运行 → 项目根目录 `data/`
- 双击 exe 运行 → `dist/data/`

> 源码运行与 exe 运行各自使用**独立**的数据目录（有意的设计），切换运行方式不会共享设置 / 任务 / 统计。

数据文件不入库（已在 `.gitignore` 中排除）。

## 🧪 测试

```bash
python -m pytest tests/
```

覆盖计时引擎的模式推进 / 轮次循环 / 截止时间计算，以及数据层的原子读写、损坏兜底与番茄记账。

## 🎨 设计说明

主色调为珊瑚橙 `#FF7F50` + 奶油底色 `#F7EEDD`，深色主题为暖咖啡变体，全部通过 CSS 变量管理，可在设置页或顶栏一键切换。
