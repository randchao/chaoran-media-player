# -*- coding: utf-8 -*-
import sys
import traceback
from datetime import datetime

from PyQt6.QtWidgets import QApplication, QMessageBox

from config import APP_NAME, app_dir


def write_startup_log(message: str):
    log_path = app_dir() / "启动日志.txt"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{timestamp}] {message}\n")
    except Exception:
        pass


def main() -> int:
    write_startup_log("正在启动超然求索媒体播放器...")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    try:
        from media_window import MediaWindow

        window = MediaWindow()
        window.show()
        return app.exec()
    except Exception as exc:
        detail = traceback.format_exc()
        write_startup_log(detail)
        QMessageBox.critical(None, APP_NAME, f"程序启动失败：\n{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
