# -*- coding: utf-8 -*-
import os
import sys
import traceback

from PyQt6.QtWidgets import QApplication, QMessageBox

from config import APP_NAME


def configure_bundled_vlc():
    """Allow python-vlc to find libvlc when the app is packed as one exe."""
    if not getattr(sys, "frozen", False):
        return
    bundle_dir = getattr(sys, "_MEIPASS", "")
    if not bundle_dir:
        return
    os.environ["PATH"] = bundle_dir + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("VLC_PLUGIN_PATH", os.path.join(bundle_dir, "plugins"))


def main() -> int:
    configure_bundled_vlc()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    try:
        from media_window import MediaWindow

        window = MediaWindow()
        window.show()
        return app.exec()
    except Exception as exc:
        detail = traceback.format_exc()
        print(detail, file=sys.stderr)
        QMessageBox.critical(None, APP_NAME, f"程序启动失败：\n{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
