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
