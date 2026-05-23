# -*- coding: utf-8 -*-
import json
import os
import sys
from pathlib import Path


APP_NAME = "超然求索媒体播放器"
APP_VERSION = "1.0.19"

VIDEO_EXTS = {
    ".mp4",
    ".mkv",
    ".avi",
    ".mov",
    ".webm",
    ".m4v",
    ".flv",
    ".wmv",
    ".3gp",
    ".mpeg",
    ".mpg",
    ".ts",
    ".mts",
    ".m2ts",
}

IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".gif",
    ".webp",
    ".tif",
    ".tiff",
}

SUPPORTED_EXTS = VIDEO_EXTS | IMAGE_EXTS


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def config_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
        base.mkdir(parents=True, exist_ok=True)
        return base / "media_player_config.json"
    return app_dir() / "media_player_config.json"


def load_config() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(data: dict):
    config_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
