"""Meklē Desktop App launcher (native Windows window via pywebview)."""

import argparse
import ctypes
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from mekle.web import create_app

IS_FROZEN = getattr(sys, "frozen", False)
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
BASE_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent
ICON_PATH = RESOURCE_DIR / "assets" / "icon.ico"


def _set_windows_app_id(app_id: str) -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def _apply_windows_taskbar_icon(window_title: str, icon_path: Path) -> None:
    """Apply custom .ico directly to the native Win32 HWND (titlebar + taskbar)."""
    if not icon_path.exists():
        return
    try:
        user32 = ctypes.windll.user32
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        WM_SETICON = 0x0080

        hicon_big = user32.LoadImageW(0, str(icon_path), IMAGE_ICON, 256, 256, LR_LOADFROMFILE)
        hicon_small = user32.LoadImageW(0, str(icon_path), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)

        for _ in range(30):
            hwnd = user32.FindWindowW(None, window_title)
            if hwnd:
                if hicon_big:
                    user32.SendMessageW(hwnd, WM_SETICON, 1, hicon_big)
                if hicon_small:
                    user32.SendMessageW(hwnd, WM_SETICON, 0, hicon_small)
                return
            time.sleep(0.15)
    except Exception:
        pass


def _fix_windowless_stdio() -> None:
    log_path = BASE_DIR / "mekle.log"
    if sys.stdout is None:
        sys.stdout = open(log_path, "a", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(log_path, "a", encoding="utf-8")


def _find_free_port(preferred: int = 8770) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_port(port: int, timeout_s: float = 6.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.25)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.12)
    return False


def main() -> None:
    _fix_windowless_stdio()

    parser = argparse.ArgumentParser(description="Meklē — 100% local AI semantic search")
    parser.add_argument("--browser", action="store_true", help="Open in browser instead of native desktop window")
    parser.add_argument("--port", type=int, default=8770, help="Preferred internal port")
    args = parser.parse_args()

    port = _find_free_port(args.port)
    url = f"http://127.0.0.1:{port}"
    app = create_app()

    if args.browser:
        def _open():
            if _wait_for_port(port):
                webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()
        uvicorn.run(app, host="127.0.0.1", port=port, log_config=None)
        return

    _set_windows_app_id("latvian.tools.mekle.1")
    import webview

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None)
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    _wait_for_port(port)

    win = webview.create_window(
        title="Meklē",
        url=url,
        width=1020,
        height=740,
        min_size=(800, 560),
        background_color="#ffffff",
    )

    def _on_shown():
        threading.Thread(
            target=_apply_windows_taskbar_icon,
            args=("Meklē", ICON_PATH),
            daemon=True,
        ).start()

    win.events.shown += _on_shown

    try:
        webview.start(icon=str(ICON_PATH) if ICON_PATH.exists() else None)
    finally:
        server.should_exit = True
        os._exit(0)


if __name__ == "__main__":
    main()
