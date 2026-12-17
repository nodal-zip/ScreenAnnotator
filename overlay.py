"""Fullscreen frozen-frame annotation overlay, shapes, text, redaction, & clipboard."""

from __future__ import annotations

import math
import time
import webbrowser
from pathlib import Path

import mss
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import QApplication, QLabel, QPlainTextEdit, QWidget

from shapes import build_inbuilt_shape, recognize_shape
from storage import ConfigManager, FaviconFetcher, save_capture
from toolbar import FloatingToolbar
from tools import (
    DRAWING_TOOLS,
    REDACT_BLUR,
    SNAP_CAPABLE_TOOLS,
    TOOL_ERASER,
    TOOL_GLOW,
    TOOL_HIGHLIGHTER,
    TOOL_LASER,
    TOOL_PEN,
    TOOL_PULSE_GLOW,
    TOOL_REDACT,
    TOOL_SHAPE,
    TOOL_SKETCH,
    TOOL_TEXT,
    LaserTrail,
    RedactItem,
    Stroke,
    TextItem,
    create_redact_patch,
    stroke_width_to_font_size,
)


class ToastLabel(QLabel):
    """Minimal floating status toast."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            """
            QLabel {
                background: rgba(24, 24, 27, 230);
                color: #FAFAFA;
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 10px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 500;
            }
            """
        )
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, duration_ms: int = 1600) -> None:
        self.setText(text)
        self.adjustSize()
        p = self.parentWidget()
        if p is not None:
            x = (p.width() - self.width()) // 2
            self.move(x, 22)
        self.show()
        self.raise_()
        self._timer.start(duration_ms)


class InlineTextEditor(QPlainTextEdit):
    """Frameless auto-sizing inline text box with isolated shortcuts."""

    commit_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setTabChangesFocus(False)
        self.textChanged.connect(self._adjust_size)
        self._font_size = 18
        self.hide()

    def open_at(self, pos: QPointF, color: QColor, font_size: int, fill_mode: str) -> None:
        self._font_size = max(12, font_size)
        font = QFont("Segoe UI")
        font.setPixelSize(self._font_size)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self.setFont(font)

        if fill_mode == "solid":
            lum = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
            fg_hex = "#09090B" if lum >= 150 else "#FAFAFA"
            bg_css = f"rgb({color.red()}, {color.green()}, {color.blue()})"
            border_css = fg_hex
        elif fill_mode == "translucent":
            fg_hex = color.name()
            bg_css = f"rgba({color.red()}, {color.green()}, {color.blue()}, 48)"
            border_css = f"rgba({color.red()}, {color.green()}, {color.blue()}, 140)"
        else:
            fg_hex = color.name()
            bg_css = "rgba(17, 17, 19, 32)"
            border_css = f"rgba({color.red()}, {color.green()}, {color.blue()}, 150)"

        self.setStyleSheet(
            f"""
            QPlainTextEdit {{
                background: {bg_css};
                color: {fg_hex};
                border: 1px dashed {border_css};
                border-radius: 6px;
                padding: 4px 6px;
                selection-background-color: rgba(59, 130, 246, 120);
            }}
            """
        )
        self.clear()
        parent = self.parentWidget()
        max_x = (parent.width() - 180) if parent else 800
        max_y = (parent.height() - 60) if parent else 600
        self.move(max(8, min(int(pos.x()), max_x)), max(8, min(int(pos.y()), max_y)))
        self._adjust_size()
        self.show()
        self.raise_()
        self.setFocus()

    def _adjust_size(self) -> None:
        fm = QFontMetrics(self.font())
        lines = (self.toPlainText() or " ").splitlines() or [" "]
        max_line_w = max(fm.horizontalAdvance(line) for line in lines)
        w = max(140, min(520, max_line_w + 28))
        line_h = fm.lineSpacing()
        h = max(line_h + 16, len(lines) * line_h + 16)
        self.resize(w, h)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_requested.emit()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.commit_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class AnnotationOverlay(QWidget):
    """Fullscreen always-on-top frozen-screen annotation canvas."""

    closed = Signal()
    autosave_changed = Signal(bool)

    def __init__(self, config: ConfigManager, favicon_fetcher: FaviconFetcher) -> None:
        super().__init__(None)
        self.config = config
        self.favicon_fetcher = favicon_fetcher

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setMouseTracking(True)

        self._dpr: float = 1.0
        self._bg_pixmap: QPixmap = QPixmap()
        self._committed_pixmap: QPixmap = QPixmap()

        self._strokes: list = []
        self._static_prefix_end: int = 0
        self._undo_stack: list[list] = []
        self._redo_stack: list[list] = []
        self._active_stroke: Stroke | None = None
        self._erasing = False
        self._erase_snapshot_taken = False

        self._tool: str = str(self.config.get("last_tool", TOOL_PEN))
        self._active_shape: str = str(self.config.get("last_shape", "rect"))
        self._redact_mode: str = REDACT_BLUR
        self._shape_origin: QPointF | None = None
        self._redact_origin: QPointF | None = None
        self._redact_rect: QRectF = QRectF()
        self._color: QColor = QColor(str(self.config.get("last_color", "#DC2626")))
        self._width: int = int(self.config.get("last_width", 4))
        self._fill_mode: str = str(self.config.get("fill_mode", "none"))
        self._canvas_shortcuts: list[QShortcut] = []

        # Shared animation timer (~33 FPS, strictly active only when Laser or Pulse Glow exists)
        self._laser = LaserTrail()
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(30)
        self._anim_timer.timeout.connect(self._on_anim_tick)

        # Hold-to-snap timer (0.35s)
        self._snap_timer = QTimer(self)
        self._snap_timer.setSingleShot(True)
        self._snap_timer.setInterval(350)
        self._snap_timer.timeout.connect(self._on_hold_snap)
        self._snap_anchor: QPointF | None = None

        # Region crop state
        self._crop_mode = False
        self._crop_origin: QPointF | None = None
        self._crop_rect: QRectF = QRectF()

        # Dock, Inline Text Editor & Toast
        self.toolbar = FloatingToolbar(self.config, self.favicon_fetcher, self)
        self.text_editor = InlineTextEditor(self)
        self.text_editor.commit_requested.connect(self._commit_text_editor)
        self.text_editor.cancel_requested.connect(self._cancel_text_editor)
        self.toast = ToastLabel(self)

        self._wire_signals()
        self._setup_shortcuts()

    def _wire_signals(self) -> None:
        self.toolbar.tool_selected.connect(self._on_tool_selected)
        self.toolbar.shape_selected.connect(self._on_shape_selected)
        self.toolbar.redact_mode_selected.connect(self._on_redact_mode_selected)
        self.toolbar.fill_mode_changed.connect(self._on_fill_mode_changed)
        self.toolbar.undo_clicked.connect(self.undo)
        self.toolbar.redo_clicked.connect(self.redo)
        self.toolbar.clear_clicked.connect(self.clear_all)
        self.toolbar.crop_clicked.connect(self._toggle_crop_mode)
        self.toolbar.copy_clicked.connect(self.copy_full_screen)
        self.toolbar.save_clicked.connect(self.save_and_copy)
        self.toolbar.autosave_toggled.connect(self._on_autosave_toggled)
        self.toolbar.theme_toggled.connect(self._on_theme_toggled)
        self.toolbar.close_clicked.connect(self.dismiss)
        self.toolbar.site_clicked.connect(self._on_site_clicked)

        self.toolbar.style_popover.color_changed.connect(self._on_color_changed)
        self.toolbar.style_popover.width_changed.connect(self._on_width_changed)

    def _setup_shortcuts(self) -> None:
        self._canvas_shortcuts = [
            QShortcut(QKeySequence("Escape"), self, self._on_escape),
            QShortcut(QKeySequence("Ctrl+Z"), self, self.undo),
            QShortcut(QKeySequence("Ctrl+Y"), self, self.redo),
            QShortcut(QKeySequence("Ctrl+Shift+Z"), self, self.redo),
            QShortcut(QKeySequence("C"), self, self.clear_all),
            QShortcut(QKeySequence("Ctrl+C"), self, self.copy_full_screen),
        ]

        tool_keys = [
            ("1", TOOL_PEN),
            ("2", TOOL_SKETCH),
            ("3", TOOL_HIGHLIGHTER),
            ("4", TOOL_GLOW),
            ("5", TOOL_PULSE_GLOW),
            ("6", TOOL_LASER),
            ("7", TOOL_ERASER),
            ("8", TOOL_SHAPE),
            ("T", TOOL_TEXT),
        ]
        for key, tool_name in tool_keys:
            sc = QShortcut(
                QKeySequence(key),
                self,
                lambda t=tool_name: self.toolbar.set_active_tool(t, emit=True),
            )
            self._canvas_shortcuts.append(sc)

    def _set_shortcuts_enabled(self, enabled: bool) -> None:
        for sc in self._canvas_shortcuts:
            sc.setEnabled(enabled)

    def _has_pulse_glow(self) -> bool:
        return any(
            isinstance(s, Stroke) and s.tool == TOOL_PULSE_GLOW for s in self._strokes
        )

    def _ensure_anim_timer(self) -> None:
        needs_anim = self.isVisible() and (
            self._laser.has_active()
            or self._has_pulse_glow()
            or (self._active_stroke is not None and self._active_stroke.tool == TOOL_PULSE_GLOW)
        )
        if needs_anim and not self._anim_timer.isActive():
            self._anim_timer.start()
        elif not needs_anim and self._anim_timer.isActive():
            self._anim_timer.stop()

    def _on_anim_tick(self) -> None:
        if not self.isVisible():
            self._anim_timer.stop()
            return
        has_laser = self._laser.prune()
        has_pulse = self._has_pulse_glow() or (
            self._active_stroke is not None and self._active_stroke.tool == TOOL_PULSE_GLOW
        )
        if not (has_laser or has_pulse):
            self._anim_timer.stop()
        self.update()

    def open_frozen(self) -> None:
        """Capture current screen instantaneously and display frozen overlay."""
        cursor_pos = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor_pos) or QGuiApplication.primaryScreen()
        screen_geo = screen.geometry()
        self._dpr = float(screen.devicePixelRatio() or 1.0)

        bg_img = self._grab_screen_mss(screen_geo, self._dpr)
        self._bg_pixmap = QPixmap.fromImage(bg_img)
        self._bg_pixmap.setDevicePixelRatio(self._dpr)

        self._strokes.clear()
        self._static_prefix_end = 0
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._active_stroke = None
        self._shape_origin = None
        self._redact_origin = None
        self._redact_rect = QRectF()
        self._cancel_text_editor()
        self._laser.clear()
        self._anim_timer.stop()
        self._crop_mode = False
        self._crop_origin = None
        self._crop_rect = QRectF()
        self.toolbar.set_crop_active(False)
        self.toolbar.close_all_flyouts()

        self._init_committed_pixmap()

        self.setGeometry(screen_geo)
        if not self.toolbar._custom_positioned:
            self.toolbar.position_default(QRect(0, 0, screen_geo.width(), screen_geo.height()))
        self.toolbar.show()
        self.toolbar.raise_()

        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.update()

    def _grab_screen_mss(self, screen_geo: QRect, dpr: float) -> QImage:
        """Capture the target screen using mss at native physical resolution."""
        target_x = round(screen_geo.x() * dpr)
        target_y = round(screen_geo.y() * dpr)
        target_w = round(screen_geo.width() * dpr)
        target_h = round(screen_geo.height() * dpr)

        with mss.mss() as sct:
            chosen = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            for mon in sct.monitors[1:]:
                if (
                    abs(mon["left"] - target_x) <= 4
                    and abs(mon["top"] - target_y) <= 4
                    and abs(mon["width"] - target_w) <= 4
                    and abs(mon["height"] - target_h) <= 4
                ):
                    chosen = mon
                    break

            raw = sct.grab(chosen)
            return QImage(
                raw.bgra,
                raw.width,
                raw.height,
                raw.width * 4,
                QImage.Format.Format_ARGB32_Premultiplied,
            ).copy()

    def _init_committed_pixmap(self) -> None:
        if self._bg_pixmap.isNull():
            return
        self._committed_pixmap = QPixmap(self._bg_pixmap.size())
        self._committed_pixmap.setDevicePixelRatio(self._dpr)
        self._committed_pixmap.fill(Qt.GlobalColor.transparent)

    def _rebuild_committed_pixmap(self) -> None:
        self._init_committed_pixmap()
        first_pulse = next(
            (i for i, s in enumerate(self._strokes) if isinstance(s, Stroke) and s.tool == TOOL_PULSE_GLOW),
            len(self._strokes),
        )
        self._static_prefix_end = first_pulse
        if self._committed_pixmap.isNull() or first_pulse == 0:
            self._ensure_anim_timer()
            return
        painter = QPainter(self._committed_pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for item in self._strokes[:first_pulse]:
            item.draw(painter)
        painter.end()
        self._ensure_anim_timer()

    def _push_undo_snapshot(self) -> None:
        self._undo_stack.append(list(self._strokes))
        if len(self._undo_stack) > 60:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(list(self._strokes))
        self._strokes = self._undo_stack.pop()
        self._rebuild_committed_pixmap()
        self.update()

    def redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(list(self._strokes))
        self._strokes = self._redo_stack.pop()
        self._rebuild_committed_pixmap()
        self.update()

    def clear_all(self) -> None:
        if not self._strokes and not self._laser.has_active():
            return
        if self._strokes:
            self._push_undo_snapshot()
            self._strokes.clear()
        self._laser.clear()
        self._rebuild_committed_pixmap()
        self.update()

    def dismiss(self) -> None:
        """Close overlay immediately; auto-save if enabled and strokes exist."""
        self._commit_text_editor()
        self._snap_timer.stop()
        self._anim_timer.stop()
        self._laser.clear()
        self.toolbar.close_all_flyouts()
        if self.config.get("auto_save", True) and self._strokes:
            rendered = self.render_final_image()
            if not rendered.isNull():
                save_capture(rendered)
        self.hide()
        self.closed.emit()

    def _on_escape(self) -> None:
        if self.text_editor.isVisible():
            self._cancel_text_editor()
            return
        if self._redact_origin is not None:
            self._redact_origin = None
            self._redact_rect = QRectF()
            self.update()
            return
        if self._crop_mode:
            self._crop_mode = False
            self._crop_origin = None
            self._crop_rect = QRectF()
            self.toolbar.set_crop_active(False)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()
            return
        if self.toolbar.any_flyout_visible():
            self.toolbar.close_all_flyouts()
            return
        self.dismiss()

    def render_final_image(self, logical_crop: QRectF | None = None) -> QImage:
        """Render background + permanent ink (Pulse Glow at peak, no Laser/UI) at native DPI."""
        if self._bg_pixmap.isNull():
            return QImage()

        full = QImage(self._bg_pixmap.size(), QImage.Format.Format_ARGB32_Premultiplied)
        full.setDevicePixelRatio(self._dpr)
        painter = QPainter(full)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.drawPixmap(0, 0, self._bg_pixmap)
        painter.drawPixmap(0, 0, self._committed_pixmap)
        for item in self._strokes[self._static_prefix_end:]:
            if isinstance(item, Stroke):
                item.draw(painter, force_peak=True)
            else:
                item.draw(painter)
        painter.end()

        if logical_crop is not None and logical_crop.width() >= 4 and logical_crop.height() >= 4:
            phys_rect = QRect(
                round(logical_crop.x() * self._dpr),
                round(logical_crop.y() * self._dpr),
                round(logical_crop.width() * self._dpr),
                round(logical_crop.height() * self._dpr),
            ).intersected(full.rect())
            if not phys_rect.isEmpty():
                cropped = full.copy(phys_rect)
                cropped.setDevicePixelRatio(self._dpr)
                return cropped
        return full

    def copy_full_screen(self) -> None:
        img = self.render_final_image()
        if img.isNull():
            return
        QApplication.clipboard().setImage(img)
        if self.config.get("auto_save", True):
            dest = save_capture(img)
            self.toast.show_message(f"Copied & Saved: {dest.name}")
        else:
            self.toast.show_message("Copied full screen to clipboard")

    def save_and_copy(self) -> None:
        img = self.render_final_image()
        if img.isNull():
            return
        QApplication.clipboard().setImage(img)
        dest: Path = save_capture(img)
        self.toast.show_message(f"Saved {dest.name} & Copied")

    def _toggle_crop_mode(self) -> None:
        self.toolbar.close_all_flyouts()
        self._crop_mode = not self._crop_mode
        self._crop_origin = None
        self._crop_rect = QRectF()
        self.toolbar.set_crop_active(self._crop_mode)
        self.setCursor(
            Qt.CursorShape.CrossCursor if self._crop_mode else Qt.CursorShape.ArrowCursor
        )
        if self._crop_mode:
            self.toast.show_message("Drag to select region to copy (Esc to cancel)", 2200)
        self.update()

    def _on_site_clicked(self, url: str) -> None:
        self.toolbar.close_all_flyouts()
        crop = self._crop_rect if (self._crop_mode and self._crop_rect.width() >= 4) else None
        img = self.render_final_image(crop)
        if not img.isNull():
            QApplication.clipboard().setImage(img)
            if self.config.get("auto_save", True):
                save_capture(img)
        self._snap_timer.stop()
        self._anim_timer.stop()
        self._laser.clear()
        self.hide()
        self.closed.emit()
        webbrowser.open_new_tab(url)

    def _on_tool_selected(self, tool: str) -> None:
        if self.text_editor.isVisible() and tool != TOOL_TEXT:
            self._commit_text_editor()
        self._tool = tool
        self.config.set("last_tool", tool)
        if self._crop_mode:
            self._crop_mode = False
            self.toolbar.set_crop_active(False)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()

    def _on_shape_selected(self, kind: str) -> None:
        self._active_shape = kind

    def _on_redact_mode_selected(self, mode: str) -> None:
        self._redact_mode = mode

    def _open_text_editor(self, pos: QPointF) -> None:
        self._set_shortcuts_enabled(False)
        font_size = stroke_width_to_font_size(self._width)
        self.text_editor.open_at(pos, self._color, font_size, self._fill_mode)

    def _commit_text_editor(self) -> None:
        if not self.text_editor.isVisible():
            return
        raw_text = self.text_editor.toPlainText()
        pos = QPointF(self.text_editor.pos())
        self.text_editor.hide()
        self.text_editor.clear()
        self._set_shortcuts_enabled(True)
        self.setFocus()
        if raw_text.strip():
            item = TextItem(
                text=raw_text.rstrip("\n"),
                pos=pos,
                color=QColor(self._color),
                font_size=stroke_width_to_font_size(self._width),
                fill_mode=self._fill_mode,
            )
            self._commit_item(item)

    def _cancel_text_editor(self) -> None:
        if self.text_editor.isVisible():
            self.text_editor.hide()
            self.text_editor.clear()
        self._set_shortcuts_enabled(True)
        self.setFocus()

    def _on_fill_mode_changed(self, mode: str) -> None:
        self._fill_mode = mode

    def _on_autosave_toggled(self, enabled: bool) -> None:
        self.config.set("auto_save", enabled)
        self.autosave_changed.emit(enabled)

    def _on_theme_toggled(self, dark: bool) -> None:
        self.config.set("theme", "dark" if dark else "light")

    def _on_color_changed(self, color: QColor) -> None:
        self._color = QColor(color)

    def _on_width_changed(self, width: int) -> None:
        self._width = width

    # --- Mouse / Stylus Drawing, Shapes & Crop Events ---

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self.toolbar.any_flyout_visible():
            self.toolbar.close_all_flyouts()

        if self.text_editor.isVisible():
            self._commit_text_editor()
            return

        pt = event.position()

        if self._crop_mode:
            self._crop_origin = pt
            self._crop_rect = QRectF(pt, pt)
            self.update()
            return

        if self._tool == TOOL_TEXT:
            self._open_text_editor(pt)
            return

        if self._tool == TOOL_REDACT:
            self._redact_origin = pt
            self._redact_rect = QRectF(pt, pt)
            self.update()
            return

        if self._tool == TOOL_LASER:
            self._laser.start_stroke(pt, self._color, max(4.0, float(self._width)))
            self._ensure_anim_timer()
            self.update()
            return

        if self._tool == TOOL_ERASER:
            self._erasing = True
            self._erase_snapshot_taken = False
            self._erase_at(pt)
            return

        if self._tool == TOOL_SHAPE:
            self._shape_origin = pt
            shift_held = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._active_stroke = Stroke(
                tool=TOOL_PEN,
                color=QColor(self._color),
                width=float(self._width),
                shape=build_inbuilt_shape(
                    self._active_shape, pt, pt, shift_held, self._fill_mode
                ),
            )
            self.update()
            return

        if self._tool in DRAWING_TOOLS:
            self._active_stroke = Stroke(
                tool=self._tool,
                color=QColor(self._color),
                width=float(self._width),
                points=[pt],
            )
            self._snap_anchor = pt
            if self._tool in SNAP_CAPABLE_TOOLS:
                self._snap_timer.start()
            if self._tool == TOOL_PULSE_GLOW:
                self._ensure_anim_timer()
            self.update()

    def mouseMoveEvent(self, event) -> None:
        pt = event.position()

        if self._crop_mode and self._crop_origin is not None:
            self._crop_rect = QRectF(self._crop_origin, pt).normalized()
            self.update()
            return

        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return

        if self._tool == TOOL_REDACT and self._redact_origin is not None:
            self._redact_rect = QRectF(self._redact_origin, pt).normalized()
            self.update()
            return

        if self._tool == TOOL_LASER:
            self._laser.add_point(pt, self._color, max(4.0, float(self._width)))
            self._ensure_anim_timer()
            self.update()
            return

        if self._tool == TOOL_ERASER and self._erasing:
            self._erase_at(pt)
            return

        if self._tool == TOOL_SHAPE and self._shape_origin is not None and self._active_stroke is not None:
            shift_held = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._active_stroke.shape = build_inbuilt_shape(
                self._active_shape, self._shape_origin, pt, shift_held, self._fill_mode
            )
            self.update()
            return

        if self._active_stroke is not None:
            if (
                self._tool == TOOL_HIGHLIGHTER
                and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                and self._active_stroke.points
            ):
                p0 = self._active_stroke.points[0]
                dx = pt.x() - p0.x()
                dy = pt.y() - p0.y()
                ang = abs(math.degrees(math.atan2(dy, dx)))
                if ang < 8.0 or abs(ang - 180.0) < 8.0:
                    end_pt = QPointF(pt.x(), p0.y())
                elif abs(ang - 90.0) < 8.0:
                    end_pt = QPointF(p0.x(), pt.y())
                else:
                    end_pt = pt
                self._active_stroke.points = [p0, end_pt]
                self._active_stroke.shape = None
                self._snap_timer.stop()
                self.update()
                return

            last = self._active_stroke.points[-1]
            if math.hypot(pt.x() - last.x(), pt.y() - last.y()) >= 1.5:
                self._active_stroke.points.append(pt)
                self._active_stroke.shape = None

            if self._tool in SNAP_CAPABLE_TOOLS and self._snap_anchor is not None:
                if math.hypot(pt.x() - self._snap_anchor.x(), pt.y() - self._snap_anchor.y()) > 6.0:
                    self._snap_anchor = pt
                    self._snap_timer.start()

            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self._crop_mode and self._crop_origin is not None:
            self._crop_rect = QRectF(self._crop_origin, event.position()).normalized()
            self._crop_origin = None
            if self._crop_rect.width() >= 6 and self._crop_rect.height() >= 6:
                cropped = self.render_final_image(self._crop_rect)
                if not cropped.isNull():
                    QApplication.clipboard().setImage(cropped)
                    if self.config.get("auto_save", True):
                        dest = save_capture(cropped)
                        self.toast.show_message(f"Cropped & Saved: {dest.name}")
                    else:
                        self.toast.show_message("Cropped region copied to clipboard")
            self._crop_mode = False
            self._crop_rect = QRectF()
            self.toolbar.set_crop_active(False)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()
            return

        if self._tool == TOOL_REDACT and self._redact_origin is not None:
            self._redact_rect = QRectF(self._redact_origin, event.position()).normalized()
            self._redact_origin = None
            if self._redact_rect.width() >= 4 and self._redact_rect.height() >= 4:
                source_img = self.render_final_image()
                patch = create_redact_patch(
                    source_img,
                    self._redact_rect,
                    self._dpr,
                    self._redact_mode,
                    self._width,
                    self._color,
                )
                if not patch.isNull():
                    self._commit_item(RedactItem(rect=QRectF(self._redact_rect), patch=patch))
            self._redact_rect = QRectF()
            self.update()
            return

        if self._tool == TOOL_LASER:
            self._laser.end_stroke(event.position(), self._color, max(4.0, float(self._width)))
            self._ensure_anim_timer()
            self.update()
            return

        if self._tool == TOOL_ERASER:
            self._erasing = False
            self._erase_snapshot_taken = False
            return

        self._snap_timer.stop()
        if self._tool == TOOL_SHAPE and self._shape_origin is not None:
            self._shape_origin = None
            if self._active_stroke is not None and self._active_stroke.shape is not None:
                br = self._active_stroke.shape.bounding_rect()
                if br.width() >= 4 or br.height() >= 4:
                    self._commit_active_stroke()
                else:
                    self._active_stroke = None
                    self.update()
            return

        if self._active_stroke is not None:
            self._commit_active_stroke()

    def _commit_active_stroke(self) -> None:
        if self._active_stroke is None:
            return
        stroke = self._active_stroke
        self._active_stroke = None
        self._commit_item(stroke)

    def _commit_item(self, item) -> None:
        self._push_undo_snapshot()
        self._strokes.append(item)
        is_pulse = isinstance(item, Stroke) and item.tool == TOOL_PULSE_GLOW
        if not is_pulse and self._static_prefix_end == len(self._strokes) - 1:
            painter = QPainter(self._committed_pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            item.draw(painter)
            painter.end()
            self._static_prefix_end = len(self._strokes)
        self._ensure_anim_timer()
        self.update()

    def _erase_at(self, pt: QPointF) -> None:
        radius = max(10.0, float(self._width) * 1.5)
        kept = [s for s in self._strokes if not s.hit_test(pt, radius)]
        if len(kept) != len(self._strokes):
            if not self._erase_snapshot_taken:
                self._push_undo_snapshot()
                self._erase_snapshot_taken = True
            self._strokes = kept
            self._rebuild_committed_pixmap()
            self.update()

    def _on_hold_snap(self) -> None:
        if self._active_stroke is None or len(self._active_stroke.points) < 6:
            return
        recognized = recognize_shape(self._active_stroke.points, fill_mode=self._fill_mode)
        if recognized is not None:
            self._active_stroke.shape = recognized
            self.update()

    def paintEvent(self, _event) -> None:
        now = time.monotonic()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if not self._bg_pixmap.isNull():
            painter.drawPixmap(0, 0, self._bg_pixmap)

        if not self._committed_pixmap.isNull():
            painter.drawPixmap(0, 0, self._committed_pixmap)

        for item in self._strokes[self._static_prefix_end:]:
            if isinstance(item, Stroke):
                item.draw(painter, pulse_time=now)
            else:
                item.draw(painter)

        if self._active_stroke is not None:
            self._active_stroke.draw(painter, pulse_time=now)

        self._laser.draw(painter, now=now)

        if self._tool == TOOL_REDACT and self._redact_origin is not None and self._redact_rect.width() >= 2:
            painter.save()
            pen = QPen(QColor("#A1A1AA"), 1.2, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(QColor(17, 17, 19, 36))
            painter.drawRect(self._redact_rect)
            painter.restore()

        if self._crop_mode:
            self._paint_crop_overlay(painter)

    def _paint_crop_overlay(self, painter: QPainter) -> None:
        painter.save()
        full_rect = QRectF(0, 0, self.width(), self.height())
        if self._crop_rect.width() >= 2 and self._crop_rect.height() >= 2:
            outer = QPainterPath()
            outer.addRect(full_rect)
            inner = QPainterPath()
            inner.addRect(self._crop_rect)
            painter.fillPath(outer.subtracted(inner), QColor(0, 0, 0, 105))

            painter.setPen(QPen(QColor("#3B82F6"), 1.5, Qt.PenStyle.SolidLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self._crop_rect)

            w_px = round(self._crop_rect.width() * self._dpr)
            h_px = round(self._crop_rect.height() * self._dpr)
            bx = self._crop_rect.left()
            by = max(4.0, self._crop_rect.top() - 22.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(24, 24, 27, 220))
            painter.drawRoundedRect(QRectF(bx, by, 86, 18), 4, 4)
            painter.setPen(QColor("#FAFAFA"))
            painter.drawText(QRectF(bx, by, 86, 18), Qt.AlignmentFlag.AlignCenter, f"{w_px} × {h_px}")
        else:
            painter.fillRect(full_rect, QColor(0, 0, 0, 85))
        painter.restore()
