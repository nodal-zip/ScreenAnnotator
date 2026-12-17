"""ScreenAnnotator: Silent Windows tray app with global Ctrl+Shift+A freeze-frame overlay."""

from __future__ import annotations

import ctypes
import logging
from logging.handlers import RotatingFileHandler
import os
import sys
import threading
from pathlib import Path

# Ensure local modules resolve regardless of current working directory
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


def _setup_rotating_logger() -> logging.Logger:
    logger = logging.getLogger("ScreenAnnotator")
    if logger.handlers:
        return logger
    logger.setLevel(logging.WARNING)
    handler = RotatingFileHandler(
        APP_DIR / "app.log",
        maxBytes=256 * 1024,
        backupCount=1,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)

    def _sys_hook(exc_type, exc_value, exc_tb) -> None:
        logger.error("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))

    def _thread_hook(args: threading.ExceptHookArgs) -> None:
        logger.error(
            "Uncaught thread exception in %s",
            args.thread.name if args.thread else "unknown",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    sys.excepthook = _sys_hook
    threading.excepthook = _thread_hook
    return logger


_LOGGER = _setup_rotating_logger()

import keyboard
from PySide6.QtCore import QByteArray, QObject, Qt, Signal, qInstallMessageHandler
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from overlay import AnnotationOverlay
from setup_autostart import is_autostart_enabled, toggle_autostart
from storage import CAPTURES_DIR, ConfigManager, FaviconFetcher, ensure_directories

TRAY_SVG = """
<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
  <rect x="2" y="2" width="20" height="20" rx="6" fill="#2563EB"/>
  <path d="M15.8 6.2a1.8 1.8 0 0 1 2.5 2.5L10.4 16.6 7 17.5l.9-3.4 7.9-7.9Z"
        stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


def _qt_message_handler(_msg_type, _context, message: str) -> None:
    if message:
        _LOGGER.warning("Qt: %s", message)


def acquire_single_instance_mutex() -> int | None:
    """Acquire a Windows named mutex to prevent duplicate background instances."""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, "Local\\ScreenAnnotator_SingleInstance_v1")
    if not handle:
        return None
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return None
    return handle


def make_tray_icon() -> QIcon:
    renderer = QSvgRenderer(QByteArray(TRAY_SVG.encode("utf-8")))
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


class HotkeyBridge(QObject):
    """Thread-safe bridge from hotkey listener to Qt main GUI thread."""

    toggle_requested = Signal()


class ScreenAnnotatorApp(QObject):
    """Main application controller managing tray, hotkey, and overlay."""

    def __init__(self, app: QApplication) -> None:
        super().__init__(app)
        self.app = app
        ensure_directories()

        self.config = ConfigManager()
        self.hotkey_str = "ctrl+shift+a"
        self.hotkey_label = "Ctrl+Shift+A"
        self.favicon_fetcher = FaviconFetcher(self)
        self.overlay = AnnotationOverlay(self.config, self.favicon_fetcher)
        self.overlay.autosave_changed.connect(
            lambda checked: self.autosave_action.setChecked(checked)
        )

        self.bridge = HotkeyBridge(self)
        self.bridge.toggle_requested.connect(self.toggle_overlay)

        self._setup_tray()
        self._register_hotkey()
        self.app.aboutToQuit.connect(self._cleanup)

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_tray_icon(), self)
        self.tray.setToolTip(f"ScreenAnnotator (Press {self.hotkey_label} to annotate)")

        menu = QMenu()

        open_action = QAction(f"Open Overlay ({self.hotkey_label})", menu)
        open_action.triggered.connect(self.open_overlay)
        menu.addAction(open_action)

        captures_action = QAction("Open Captures Folder", menu)
        captures_action.triggered.connect(self.open_captures_folder)
        menu.addAction(captures_action)

        menu.addSeparator()

        self.autosave_action = QAction("Toggle Auto-Save", menu)
        self.autosave_action.setCheckable(True)
        self.autosave_action.setChecked(bool(self.config.get("auto_save", True)))
        self.autosave_action.triggered.connect(self._on_toggle_autosave)
        menu.addAction(self.autosave_action)

        self.autostart_action = QAction("Auto-Start on Boot", menu)
        self.autostart_action.setCheckable(True)
        self.autostart_action.setChecked(is_autostart_enabled())
        self.autostart_action.triggered.connect(self._on_toggle_autostart)
        menu.addAction(self.autostart_action)

        menu.addSeparator()

        exit_action = QAction("Exit", menu)
        exit_action.triggered.connect(self.app.quit)
        menu.addAction(exit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _register_hotkey(self) -> None:
        keyboard.add_hotkey(
            "ctrl+shift+a",
            lambda: self.bridge.toggle_requested.emit(),
            suppress=True,
        )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_overlay()

    def open_overlay(self) -> None:
        if not self.overlay.isVisible():
            self.overlay.open_frozen()

    def toggle_overlay(self) -> None:
        if self.overlay.isVisible():
            self.overlay.dismiss()
        else:
            self.overlay.open_frozen()

    def open_captures_folder(self) -> None:
        ensure_directories()
        os.startfile(str(CAPTURES_DIR))

    def _on_toggle_autosave(self, checked: bool) -> None:
        self.config.set("auto_save", checked)

    def _on_toggle_autostart(self, _checked: bool) -> None:
        try:
            new_state = toggle_autostart()
            self.autostart_action.setChecked(new_state)
        except Exception as exc:
            _LOGGER.warning("Failed to toggle autostart: %s", exc)
            self.autostart_action.setChecked(is_autostart_enabled())

    def _cleanup(self) -> None:
        try:
            keyboard.unhook_all_hotkeys()
        except Exception:
            pass


def main() -> int:
    mutex_handle = acquire_single_instance_mutex()
    if mutex_handle is None:
        return 0

    qInstallMessageHandler(_qt_message_handler)
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("ScreenAnnotator")

    _controller = ScreenAnnotatorApp(app)
    code = app.exec()

    ctypes.windll.kernel32.CloseHandle(mutex_handle)
    return code


if __name__ == "__main__":
    sys.exit(main())
