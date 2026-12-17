"""Light-first right dock, qtawesome icons, ColorSwatchButton 48-shade picker, & site dock."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from urllib.parse import urlparse

import qtawesome as qta
from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QRadioButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shapes import INBUILT_SHAPES
from storage import (
    APP_DIR,
    ConfigManager,
    FaviconFetcher,
    extract_domain,
    file_sha256,
    get_cached_favicon,
    image_visual_signature,
    save_custom_favicon,
    signatures_similar,
)

# 6 columns x 8 rows = 48 unique, visibly distinct curated shades
PALETTE_48: list[str] = [
    # Row 1: Neutrals
    "#000000", "#27272A", "#52525B", "#A1A1AA", "#E4E4E7", "#FFFFFF",
    # Row 2: Reds & Roses
    "#881337", "#BE123C", "#DC2626", "#EF4444", "#FB7185", "#FECDD3",
    # Row 3: Oranges & Ambers
    "#7C2D12", "#C2410C", "#EA580C", "#F97316", "#FB923C", "#FED7AA",
    # Row 4: Yellows & Golds
    "#713F12", "#A16207", "#CA8A04", "#EAB308", "#FACC15", "#FEF08A",
    # Row 5: Greens & Emeralds
    "#14532D", "#15803D", "#16A34A", "#22C55E", "#4ADE80", "#BBF7D0",
    # Row 6: Teals & Cyans
    "#134E4A", "#0F766E", "#0D9488", "#06B6D4", "#22D3EE", "#A5F3FC",
    # Row 7: Blues & Sky
    "#1E3A8A", "#1D4ED8", "#2563EB", "#3B82F6", "#60A5FA", "#BFDBFE",
    # Row 8: Indigos, Purples & Pinks
    "#4C1D95", "#6D28D9", "#7C3AED", "#A855F7", "#EC4899", "#FBCFE8",
]

BRUSH_TOOLS: list[tuple[str, str, str]] = [
    ("pen", "Pen", "Pen (1)"),
    ("sketch", "Sketch", "Sketch (2)"),
    ("highlighter", "Highlighter", "Highlighter (3)"),
    ("glow", "Glow Pen", "Glow Pen (4)"),
    ("pulse_glow", "Pulse Glow", "Pulse Glow (5)"),
    ("laser", "Laser", "Laser (6)"),
]

BRUSH_LABEL_MAP: dict[str, str] = {k: lbl for k, lbl, _ in BRUSH_TOOLS}

QTA_MAP: dict[str, str] = {
    "close": "ph.x",
    "pen": "ph.pen-nib",
    "sketch": "ph.pencil-simple",
    "highlighter": "ph.highlighter-circle",
    "glow": "ph.sparkle",
    "pulse_glow": "ph.star-four",
    "laser": "ph.target",
    "shapes": "ph.polygon",
    "line": "ph.line-segment",
    "arrow": "ph.arrow-up-right",
    "rect": "ph.square",
    "rounded_rect": "ph.rectangle",
    "ellipse": "ph.circle",
    "triangle": "ph.triangle",
    "diamond": "ph.diamond",
    "callout": "ph.chat-centered",
    "text": "ph.text-t",
    "blur": "ph.drop",
    "pixelate": "ph.squares-four",
    "solid": "ph.rectangle",
    "eraser": "ph.eraser",
    "undo": "ph.arrow-u-up-left",
    "redo": "ph.arrow-u-up-right",
    "clear": "ph.trash",
    "crop": "ph.crop",
    "copy": "ph.copy",
    "plus": "ph.plus",
    "sun": "ph.sun",
    "moon": "ph.moon",
    "palette": "ph.palette",
}

MONOGRAM_COLORS: list[str] = [
    "#2563EB", "#7C3AED", "#0D9488", "#DC2626", "#D97706", "#059669", "#4F46E5", "#DB2777"
]


def _target_dpr() -> float:
    screen = QGuiApplication.primaryScreen()
    return max(2.0, float(screen.devicePixelRatio())) if screen else 2.0


def qta_icon(key: str, color: str) -> QIcon:
    """Return a crisp uniform Phosphor icon from qtawesome."""
    name = QTA_MAP.get(key, "ph.circle")
    return qta.icon(name, color=color)


def make_style_badge_icon(
    color: QColor, width_px: int, text_color: str, border_color: str
) -> QIcon:
    """Render bold active color dot + numeric size badge (e.g. '4px')."""
    dpr = _target_dpr()
    w, h = round(28 * dpr), round(22 * dpr)
    pix = QPixmap(w, h)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    dot_r = round(5.5 * dpr)
    cx = round(w * 0.5)
    cy = round(6.5 * dpr)
    p.setPen(QPen(QColor(border_color), max(1.0, dpr * 0.75)))
    p.setBrush(color)
    p.drawEllipse(QPoint(cx, cy), dot_r, dot_r)

    p.setPen(QColor(text_color))
    font = QFont("Segoe UI")
    font.setWeight(QFont.Weight.DemiBold)
    font.setPixelSize(round(8.5 * dpr))
    p.setFont(font)
    p.drawText(QRect(0, round(12 * dpr), w, round(10 * dpr)), Qt.AlignmentFlag.AlignCenter, f"{width_px}px")
    p.end()
    pix.setDevicePixelRatio(dpr)
    return QIcon(pix)


def make_monogram_icon(name: str, url: str) -> QIcon:
    """Crisp minimal single-letter monogram badge with subtle accent color."""
    domain = extract_domain(url)
    ch = (name.strip()[:1] or domain.replace("www.", "")[:1] or "?").upper()
    idx = sum(ord(c) for c in (name or url)) % len(MONOGRAM_COLORS)
    accent = QColor(MONOGRAM_COLORS[idx])
    dpr = _target_dpr()
    px = round(22 * dpr)
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    bg = QColor(accent)
    bg.setAlpha(34)
    p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 110), max(1.0, dpr * 0.75)))
    p.setBrush(bg)
    p.drawRoundedRect(1, 1, px - 2, px - 2, 5 * dpr, 5 * dpr)
    p.setPen(accent)
    font = QFont("Segoe UI")
    font.setWeight(QFont.Weight.Bold)
    font.setPixelSize(round(11 * dpr))
    p.setFont(font)
    p.drawText(QRect(0, 0, px, px), Qt.AlignmentFlag.AlignCenter, ch)
    p.end()
    pix.setDevicePixelRatio(dpr)
    return QIcon(pix)


def _load_rounded_icon(file_path: Path, size: int = 22) -> QIcon | None:
    resolved = file_path if file_path.is_absolute() else (APP_DIR / file_path)
    if not resolved.exists():
        return None
    dpr = _target_dpr()
    px = round(size * dpr)
    src = QPixmap(str(resolved))
    if src.isNull():
        return None
    scaled = src.scaled(
        px, px, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
    )
    out = QPixmap(px, px)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    clip = QPainterPath()
    clip.addRoundedRect(0, 0, px, px, 5.0 * dpr, 5.0 * dpr)
    p.setClipPath(clip)
    p.drawPixmap(0, 0, scaled)
    p.end()
    out.setDevicePixelRatio(dpr)
    return QIcon(out)


def _theme_tokens(dark: bool) -> dict[str, str]:
    if dark:
        return {
            "bg": "rgba(24, 24, 27, 242)",
            "border": "rgba(255, 255, 255, 26)",
            "fg": "#E4E4E7",
            "muted": "#A1A1AA",
            "hover": "#27272A",
            "active_bg": "rgba(37, 99, 235, 52)",
            "active_fg": "#60A5FA",
            "active_border": "rgba(96, 165, 250, 100)",
            "divider": "rgba(255, 255, 255, 24)",
            "input_bg": "#27272A",
        }
    return {
        "bg": "rgba(255, 255, 255, 245)",
        "border": "#E4E4E7",
        "fg": "#27272A",
        "muted": "#52525B",
        "hover": "#F4F4F5",
        "active_bg": "#EFF6FF",
        "active_fg": "#2563EB",
        "active_border": "#BFDBFE",
        "divider": "#E4E4E7",
        "input_bg": "#F4F4F5",
    }


def _apply_panel_shadow(widget: QWidget) -> None:
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(18)
    shadow.setOffset(0, 3)
    shadow.setColor(QColor(0, 0, 0, 28))
    widget.setGraphicsEffect(shadow)


class ColorSwatchButton(QPushButton):
    """Custom-painted color swatch immune to QSS background cascade overrides."""

    def __init__(
        self,
        hex_code: str | None,
        circle: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._color: QColor | None = QColor(hex_code) if hex_code else None
        self._circle = circle
        self._selected = False
        self._dark = False
        self._hovered = False
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if hex_code:
            self.setToolTip(hex_code.upper())

    def swatch_hex(self) -> str:
        return self._color.name().upper() if self._color is not None else ""

    def set_swatch_color(self, hex_code: str | None) -> None:
        self._color = QColor(hex_code) if hex_code else None
        self.setEnabled(self._color is not None)
        self.setToolTip(self._color.name().upper() if self._color else "")
        self.update()

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self.update()

    def set_dark(self, dark: bool) -> None:
        if self._dark != dark:
            self._dark = dark
            self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(2.0, 2.0, -2.0, -2.0)

        if self._color is None:
            border_c = QColor("#52525B") if self._dark else QColor("#D4D4D8")
            p.setPen(QPen(border_c, 1.0, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self._circle:
                p.drawEllipse(r)
            else:
                p.drawRoundedRect(r, 4.0, 4.0)
            return

        hairline = QColor("#52525B") if self._dark else QColor("#D4D4D8")
        p.setPen(QPen(hairline, 1.0))
        p.setBrush(self._color)
        if self._circle:
            p.drawEllipse(r)
        else:
            p.drawRoundedRect(r, 4.0, 4.0)

        if self._selected:
            ring_c = QColor("#60A5FA") if self._dark else QColor("#2563EB")
            outer = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
            p.setPen(QPen(ring_c, 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self._circle:
                p.drawEllipse(outer)
            else:
                p.drawRoundedRect(outer, 5.0, 5.0)
        elif self._hovered:
            hover_c = QColor("#FAFAFA") if self._dark else QColor("#27272A")
            hover_c.setAlpha(140)
            outer = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
            p.setPen(QPen(hover_c, 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self._circle:
                p.drawEllipse(outer)
            else:
                p.drawRoundedRect(outer, 5.0, 5.0)


class BrushFlyout(QFrame):
    """Left flyout showing all 6 pen modes with Icon + Short Name."""

    brush_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FlyoutPanel")
        _apply_panel_shadow(self)
        self._dark = False
        self._active = "pen"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)

        self._buttons: dict[str, QPushButton] = {}
        for key, label, _tip in BRUSH_TOOLS:
            btn = QPushButton(f"  {label}")
            btn.setCheckable(True)
            btn.setFixedHeight(32)
            btn.setMinimumWidth(132)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(partial(self._pick, key))
            layout.addWidget(btn)
            self._buttons[key] = btn

        self.adjustSize()
        self.hide()

    def _pick(self, key: str) -> None:
        self.set_active(key)
        self.brush_selected.emit(key)
        self.hide()

    def set_active(self, key: str) -> None:
        self._active = key
        for k, b in self._buttons.items():
            b.setChecked(k == key)

    def apply_theme(self, dark: bool) -> None:
        self._dark = dark
        t = _theme_tokens(dark)
        self.setStyleSheet(
            f"""
            QFrame#FlyoutPanel {{
                background: {t["bg"]};
                border: 1px solid {t["border"]};
                border-radius: 12px;
            }}
            QPushButton {{
                background: transparent;
                color: {t["fg"]};
                border: 1px solid transparent;
                border-radius: 8px;
                padding: 4px 10px;
                text-align: left;
                font-size: 12px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background: {t["hover"]};
            }}
            QPushButton:checked {{
                background: {t["active_bg"]};
                color: {t["active_fg"]};
                border: 1px solid {t["active_border"]};
            }}
            """
        )
        for k, b in self._buttons.items():
            col = t["active_fg"] if k == self._active else t["fg"]
            b.setIcon(qta_icon(k, col))
            b.setIconSize(QSize(16, 16))


class ShapesFlyout(QFrame):
    """Left-opening 4x2 flyout grid of inbuilt geometric shapes."""

    shape_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FlyoutPanel")
        _apply_panel_shadow(self)
        self._dark = False
        self._active = "rect"
        grid = QGridLayout(self)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setSpacing(4)

        self._buttons: dict[str, QToolButton] = {}
        for idx, (key, label) in enumerate(INBUILT_SHAPES):
            btn = QToolButton()
            btn.setCheckable(True)
            btn.setFixedSize(34, 34)
            btn.setIconSize(QSize(18, 18))
            btn.setToolTip(f"{label} (Hold Shift to constrain)")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(partial(self._pick, key))
            grid.addWidget(btn, idx // 4, idx % 4)
            self._buttons[key] = btn

        self.adjustSize()
        self.hide()

    def _pick(self, key: str) -> None:
        self.set_active(key)
        self.shape_selected.emit(key)
        self.hide()

    def set_active(self, key: str) -> None:
        self._active = key
        for k, b in self._buttons.items():
            b.setChecked(k == key)

    def apply_theme(self, dark: bool) -> None:
        self._dark = dark
        t = _theme_tokens(dark)
        self.setStyleSheet(
            f"""
            QFrame#FlyoutPanel {{
                background: {t["bg"]};
                border: 1px solid {t["border"]};
                border-radius: 12px;
            }}
            QToolButton {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 8px;
            }}
            QToolButton:hover {{
                background: {t["hover"]};
            }}
            QToolButton:checked {{
                background: {t["active_bg"]};
                border: 1px solid {t["active_border"]};
            }}
            """
        )
        for k, b in self._buttons.items():
            col = t["active_fg"] if k == self._active else t["fg"]
            b.setIcon(qta_icon(k, col))


class RedactFlyout(QFrame):
    """Left-opening flyout for Blur, Pixelate, and Solid Redact."""

    mode_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FlyoutPanel")
        _apply_panel_shadow(self)
        self._dark = False
        self._active = "blur"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)

        self._buttons: dict[str, QPushButton] = {}
        for key, label in (
            ("blur", "  Blur (Gaussian)"),
            ("pixelate", "  Pixelate (Mosaic)"),
            ("solid", "  Solid Redact"),
        ):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setFixedHeight(32)
            btn.setMinimumWidth(148)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(partial(self._pick, key))
            layout.addWidget(btn)
            self._buttons[key] = btn

        self.adjustSize()
        self.hide()

    def _pick(self, key: str) -> None:
        self.set_active(key)
        self.mode_selected.emit(key)
        self.hide()

    def set_active(self, key: str) -> None:
        self._active = key
        for k, b in self._buttons.items():
            b.setChecked(k == key)

    def apply_theme(self, dark: bool) -> None:
        self._dark = dark
        t = _theme_tokens(dark)
        self.setStyleSheet(
            f"""
            QFrame#FlyoutPanel {{
                background: {t["bg"]};
                border: 1px solid {t["border"]};
                border-radius: 12px;
            }}
            QPushButton {{
                background: transparent;
                color: {t["fg"]};
                border: 1px solid transparent;
                border-radius: 8px;
                padding: 4px 10px;
                text-align: left;
                font-size: 12px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background: {t["hover"]};
            }}
            QPushButton:checked {{
                background: {t["active_bg"]};
                color: {t["active_fg"]};
                border: 1px solid {t["active_border"]};
            }}
            """
        )
        for k, b in self._buttons.items():
            col = t["active_fg"] if k == self._active else t["fg"]
            b.setIcon(qta_icon(k, col))
            b.setIconSize(QSize(16, 16))


class StrokePreviewDot(QWidget):
    """Live stroke-size preview dot inside StylePopover."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(42, 42)
        self._color = QColor("#DC2626")
        self._width = 4

    def set_preview(self, color: QColor, width: int) -> None:
        self._color = QColor(color)
        self._width = width
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        r = max(1.5, min(20.0, float(self._width) * 0.5))
        p.drawEllipse(QPoint(self.width() // 2, self.height() // 2), int(r), int(r))


class _SatValSquare(QWidget):
    """Fast 2D Saturation-Value picker square using QPainter."""

    sv_changed = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(192, 106)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._hue = 0
        self._sat = 255
        self._val = 255

    def set_hsv(self, h: int, s: int, v: int) -> None:
        self._hue = max(0, min(359, h))
        self._sat = max(0, min(255, s))
        self._val = max(0, min(255, v))
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()

        hue_col = QColor.fromHsv(self._hue, 255, 255)
        horiz = QLinearGradient(0, 0, rect.width(), 0)
        horiz.setColorAt(0.0, QColor("#FFFFFF"))
        horiz.setColorAt(1.0, hue_col)
        p.fillRect(rect, horiz)

        vert = QLinearGradient(0, 0, 0, rect.height())
        vert.setColorAt(0.0, QColor(0, 0, 0, 0))
        vert.setColorAt(1.0, QColor(0, 0, 0, 255))
        p.fillRect(rect, vert)

        cx = int((self._sat / 255.0) * (rect.width() - 1))
        cy = int((1.0 - self._val / 255.0) * (rect.height() - 1))
        p.setPen(QPen(QColor("#FFFFFF"), 2.0))
        p.drawEllipse(QPoint(cx, cy), 5, 5)
        p.setPen(QPen(QColor("#000000"), 1.0))
        p.drawEllipse(QPoint(cx, cy), 6, 6)

    def _pick_at(self, pos: QPoint) -> None:
        x = max(0, min(self.width() - 1, pos.x()))
        y = max(0, min(self.height() - 1, pos.y()))
        self._sat = round((x / max(1, self.width() - 1)) * 255)
        self._val = round((1.0 - y / max(1, self.height() - 1)) * 255)
        self.update()
        self.sv_changed.emit(self._sat, self._val)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pick_at(event.position().toPoint())

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._pick_at(event.position().toPoint())


class _HueBar(QWidget):
    """Fast horizontal Hue bar (0..359)."""

    hue_changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(192, 16)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hue = 0

    def set_hue(self, h: int) -> None:
        self._hue = max(0, min(359, h))
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        grad = QLinearGradient(0, 0, self.width(), 0)
        for i in range(7):
            grad.setColorAt(i / 6.0, QColor.fromHsv(min(359, i * 60), 255, 255))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(0, 2, self.width(), self.height() - 4, 4, 4)

        x = int((self._hue / 359.0) * (self.width() - 1))
        p.setPen(QPen(QColor("#FFFFFF"), 2.0))
        p.setBrush(QColor.fromHsv(self._hue, 255, 255))
        p.drawEllipse(QPoint(x, self.height() // 2), 6, 6)

    def _pick_at(self, pos: QPoint) -> None:
        x = max(0, min(self.width() - 1, pos.x()))
        self._hue = round((x / max(1, self.width() - 1)) * 359)
        self.update()
        self.hue_changed.emit(self._hue)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pick_at(event.position().toPoint())

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._pick_at(event.position().toPoint())


class InlineCustomColorWidget(QWidget):
    """Zero-lag inline HSV + Hex color picker."""

    color_picked = Signal(QColor)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hue = 0
        self._sat = 220
        self._val = 220

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(6)

        self.sv_square = _SatValSquare(self)
        self.hue_bar = _HueBar(self)
        layout.addWidget(self.sv_square)
        layout.addWidget(self.hue_bar)

        hex_row = QHBoxLayout()
        hex_row.setSpacing(6)
        lbl = QLabel("Hex")
        self.hex_input = QLineEdit("#DC2626")
        self.hex_input.setMaxLength(7)
        self.hex_input.setFixedHeight(26)
        hex_row.addWidget(lbl)
        hex_row.addWidget(self.hex_input, 1)
        layout.addLayout(hex_row)

        self.sv_square.sv_changed.connect(self._on_sv)
        self.hue_bar.hue_changed.connect(self._on_hue)
        self.hex_input.textEdited.connect(self._on_hex_edited)

    def set_color(self, color: QColor) -> None:
        h, s, v, _ = color.getHsv()
        self._hue = max(0, h)
        self._sat = s
        self._val = v
        self.sv_square.set_hsv(self._hue, self._sat, self._val)
        self.hue_bar.set_hue(self._hue)
        self.hex_input.blockSignals(True)
        self.hex_input.setText(color.name().upper())
        self.hex_input.blockSignals(False)

    def _emit_current(self) -> None:
        col = QColor.fromHsv(self._hue, self._sat, self._val)
        self.hex_input.blockSignals(True)
        self.hex_input.setText(col.name().upper())
        self.hex_input.blockSignals(False)
        self.color_picked.emit(col)

    def _on_sv(self, s: int, v: int) -> None:
        self._sat = s
        self._val = v
        self._emit_current()

    def _on_hue(self, h: int) -> None:
        self._hue = h
        self.sv_square.set_hsv(self._hue, self._sat, self._val)
        self._emit_current()

    def _on_hex_edited(self, text: str) -> None:
        t = text.strip()
        if not t.startswith("#"):
            t = f"#{t}"
        if len(t) == 7:
            col = QColor(t)
            if col.isValid():
                h, s, v, _ = col.getHsv()
                self._hue = max(0, h)
                self._sat = s
                self._val = v
                self.sv_square.set_hsv(self._hue, self._sat, self._val)
                self.hue_bar.set_hue(self._hue)
                self.color_picked.emit(col)


class StylePopover(QFrame):
    """Left popover: 48 custom-painted swatches, recent colors, inline custom picker, stroke & fill."""

    color_changed = Signal(QColor)
    width_changed = Signal(int)
    fill_mode_changed = Signal(str)

    def __init__(self, config: ConfigManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StylePopover")
        _apply_panel_shadow(self)
        self.config = config
        self._dark = False
        self._current_color = QColor("#DC2626")
        self._current_width = 4
        self._fill_mode = "none"
        self._recent_colors: list[str] = list(config.get("recent_colors", []))[:6]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # 6x8 = 48 curated shades using ColorSwatchButton (custom paintEvent, no QSS conflict)
        grid = QGridLayout()
        grid.setSpacing(4)
        self._swatch_buttons: list[ColorSwatchButton] = []
        for idx, hex_code in enumerate(PALETTE_48):
            btn = ColorSwatchButton(hex_code, circle=False, parent=self)
            btn.setFixedSize(28, 22)
            btn.clicked.connect(partial(self._select_hex, hex_code, True))
            grid.addWidget(btn, idx // 6, idx % 6)
            self._swatch_buttons.append(btn)
        layout.addLayout(grid)

        # Recent Colors row + Inline Custom Picker toggle
        recent_row = QHBoxLayout()
        recent_row.setSpacing(4)
        self._recent_btns: list[ColorSwatchButton] = []
        for i in range(6):
            rb = ColorSwatchButton(None, circle=True, parent=self)
            rb.setFixedSize(22, 22)
            rb.clicked.connect(partial(self._pick_recent, i))
            recent_row.addWidget(rb)
            self._recent_btns.append(rb)

        self.custom_toggle_btn = QPushButton("Custom")
        self.custom_toggle_btn.setObjectName("PopoverActionBtn")
        self.custom_toggle_btn.setCheckable(True)
        self.custom_toggle_btn.setFixedHeight(24)
        self.custom_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.custom_toggle_btn.clicked.connect(self._toggle_custom_picker)
        recent_row.addWidget(self.custom_toggle_btn, 1)
        layout.addLayout(recent_row)

        # Inline Custom Color Picker
        self.inline_picker = InlineCustomColorWidget(self)
        self.inline_picker.color_picked.connect(lambda c: self._select_color(c, record_recent=False))
        self.inline_picker.hide()
        layout.addWidget(self.inline_picker)

        # Stroke presets + slider + live dot preview
        stroke_hdr = QHBoxLayout()
        self._width_title = QLabel("Stroke")
        self._width_val_label = QLabel("4 px")
        self._width_val_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        stroke_hdr.addWidget(self._width_title)
        stroke_hdr.addWidget(self._width_val_label)
        layout.addLayout(stroke_hdr)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(1, 40)
        self.slider.setValue(4)
        self.slider.valueChanged.connect(self._on_slider_changed)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(4)
        for label, px in (("2px", 2), ("5px", 5), ("10px", 10), ("18px", 18)):
            pb = QPushButton(label)
            pb.setObjectName("PopoverActionBtn")
            pb.setFixedHeight(24)
            pb.setCursor(Qt.CursorShape.PointingHandCursor)
            pb.clicked.connect(partial(self.slider.setValue, px))
            preset_row.addWidget(pb)
        layout.addLayout(preset_row)

        slider_row = QHBoxLayout()
        slider_row.setSpacing(8)
        self.preview_dot = StrokePreviewDot(self)
        slider_row.addWidget(self.slider, 1)
        slider_row.addWidget(self.preview_dot)
        layout.addLayout(slider_row)

        # Shape Fill toggle: None / Soft 25% / Solid
        self._fill_title = QLabel("Shape Fill")
        layout.addWidget(self._fill_title)
        fill_row = QHBoxLayout()
        fill_row.setSpacing(4)
        self._fill_buttons: dict[str, QPushButton] = {}
        for mode, label in (("none", "None"), ("translucent", "Soft 25%"), ("solid", "Solid")):
            b = QPushButton(label)
            b.setObjectName("PopoverActionBtn")
            b.setCheckable(True)
            b.setFixedHeight(26)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(partial(self._select_fill_mode, mode))
            fill_row.addWidget(b)
            self._fill_buttons[mode] = b
        layout.addLayout(fill_row)

        self.adjustSize()
        self.hide()

    def apply_theme(self, dark: bool) -> None:
        self._dark = dark
        t = _theme_tokens(dark)
        self.setStyleSheet(
            f"""
            QFrame#StylePopover {{
                background: {t["bg"]};
                border: 1px solid {t["border"]};
                border-radius: 12px;
            }}
            QLabel {{
                color: {t["fg"]};
                font-size: 11px;
                font-weight: 600;
                background: transparent;
            }}
            QLineEdit {{
                background: {t["input_bg"]};
                color: {t["fg"]};
                border: 1px solid {t["border"]};
                border-radius: 6px;
                padding: 2px 6px;
                font-size: 11px;
            }}
            QPushButton#PopoverActionBtn {{
                background: {t["input_bg"]};
                color: {t["fg"]};
                border: 1px solid {t["border"]};
                border-radius: 6px;
                font-size: 11px;
                padding: 2px 6px;
            }}
            QPushButton#PopoverActionBtn:hover {{
                background: {t["hover"]};
            }}
            QPushButton#PopoverActionBtn:checked {{
                background: {t["active_bg"]};
                color: {t["active_fg"]};
                border: 1px solid {t["active_border"]};
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                background: {t["border"]};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: {t["active_fg"]};
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }}
            """
        )
        self._width_val_label.setStyleSheet(f"color: {t['muted']}; font-size: 11px; font-weight: 500;")
        self.custom_toggle_btn.setIcon(qta_icon("palette", t["fg"]))
        for btn in self._swatch_buttons:
            btn.set_dark(dark)
        for rb in self._recent_btns:
            rb.set_dark(dark)
        self._refresh_swatches()
        self._refresh_recent()

    def set_state(self, color: QColor, width: int, fill_mode: str) -> None:
        self._current_color = QColor(color)
        self._current_width = width
        self._fill_mode = fill_mode
        self.slider.blockSignals(True)
        self.slider.setValue(width)
        self.slider.blockSignals(False)
        self._width_val_label.setText(f"{width} px")
        self.preview_dot.set_preview(self._current_color, width)
        self.inline_picker.set_color(self._current_color)
        for m, btn in self._fill_buttons.items():
            btn.setChecked(m == fill_mode)
        self._refresh_swatches()
        self._refresh_recent()

    def _refresh_swatches(self) -> None:
        cur = self._current_color.name().upper()
        for btn in self._swatch_buttons:
            btn.set_selected(btn.swatch_hex() == cur)

    def _refresh_recent(self) -> None:
        cur = self._current_color.name().upper()
        for i, rb in enumerate(self._recent_btns):
            if i < len(self._recent_colors):
                hx = self._recent_colors[i].upper()
                rb.set_swatch_color(hx)
                rb.set_selected(hx == cur)
            else:
                rb.set_swatch_color(None)
                rb.set_selected(False)

    def _select_hex(self, hex_code: str, record_recent: bool = True) -> None:
        self._select_color(QColor(hex_code), record_recent=record_recent)

    def _pick_recent(self, idx: int) -> None:
        if idx < len(self._recent_colors):
            self._select_color(QColor(self._recent_colors[idx]), record_recent=False)

    def _toggle_custom_picker(self, checked: bool) -> None:
        self.inline_picker.setVisible(checked)
        if checked:
            self.inline_picker.set_color(self._current_color)
        self.adjustSize()

    def _select_color(self, color: QColor, record_recent: bool = True) -> None:
        self._current_color = QColor(color)
        hx = self._current_color.name().upper()
        if record_recent:
            if hx in self._recent_colors:
                self._recent_colors.remove(hx)
            self._recent_colors.insert(0, hx)
            self._recent_colors = self._recent_colors[:6]
            self.config.set("recent_colors", self._recent_colors)
        self.preview_dot.set_preview(self._current_color, self._current_width)
        self._refresh_swatches()
        self._refresh_recent()
        self.color_changed.emit(QColor(color))

    def _on_slider_changed(self, value: int) -> None:
        self._current_width = value
        self._width_val_label.setText(f"{value} px")
        self.preview_dot.set_preview(self._current_color, value)
        self.width_changed.emit(value)

    def _select_fill_mode(self, mode: str) -> None:
        self._fill_mode = mode
        for m, btn in self._fill_buttons.items():
            btn.setChecked(m == mode)
        self.fill_mode_changed.emit(mode)


class SiteEditorPopover(QFrame):
    """Non-blocking frameless floating popover to Add or Edit a Quick-Launch site."""

    site_saved = Signal(dict, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SiteEditorPopover")
        _apply_panel_shadow(self)
        self._dark = False
        self._edit_index = -1
        self._custom_icon_file: str = ""
        self._existing_icon_path: str = ""
        self.setFixedWidth(290)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        self._title_lbl = QLabel("Add Website")
        layout.addWidget(self._title_lbl)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Site Name (optional)")
        layout.addWidget(self.name_input)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://example.com")
        layout.addWidget(self.url_input)

        self._icon_lbl = QLabel("Icon")
        layout.addWidget(self._icon_lbl)

        self.radio_auto = QRadioButton("Auto-fetch from URL")
        self.radio_custom = QRadioButton("Upload Custom Icon...")
        self._mode_group = QButtonGroup(self)
        self._mode_group.addButton(self.radio_auto)
        self._mode_group.addButton(self.radio_custom)
        self.radio_auto.setChecked(True)
        layout.addWidget(self.radio_auto)

        custom_row = QHBoxLayout()
        custom_row.addWidget(self.radio_custom)
        self.browse_btn = QPushButton("Browse...")
        self.browse_btn.setFixedHeight(24)
        self.browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_btn.clicked.connect(self._pick_icon_file)
        custom_row.addWidget(self.browse_btn)
        layout.addLayout(custom_row)

        self.file_label = QLabel("")
        self.file_label.setWordWrap(True)
        layout.addWidget(self.file_label)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setFixedHeight(28)
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.hide)

        self.save_btn = QPushButton("Save")
        self.save_btn.setFixedHeight(28)
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._on_save)

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

        self.adjustSize()
        self.hide()

    def apply_theme(self, dark: bool) -> None:
        self._dark = dark
        t = _theme_tokens(dark)
        self.setStyleSheet(
            f"""
            QFrame#SiteEditorPopover {{
                background: {t["bg"]};
                border: 1px solid {t["border"]};
                border-radius: 12px;
            }}
            QLabel {{
                color: {t["fg"]};
                font-size: 11px;
                font-weight: 600;
                background: transparent;
            }}
            QRadioButton {{
                color: {t["muted"]};
                font-size: 11px;
                background: transparent;
            }}
            QLineEdit {{
                background: {t["input_bg"]};
                color: {t["fg"]};
                border: 1px solid {t["border"]};
                border-radius: 6px;
                padding: 5px 8px;
                font-size: 12px;
            }}
            QPushButton {{
                background: {t["input_bg"]};
                color: {t["fg"]};
                border: 1px solid {t["border"]};
                border-radius: 6px;
                padding: 3px 10px;
                font-size: 11px;
            }}
            QPushButton:hover {{
                background: {t["hover"]};
            }}
            """
        )
        self.file_label.setStyleSheet(f"color: {t['muted']}; font-size: 10px; font-weight: 400;")

    def open_for_add(self) -> None:
        self._edit_index = -1
        self._custom_icon_file = ""
        self._existing_icon_path = ""
        self._title_lbl.setText("Add Website")
        self.name_input.clear()
        self.url_input.clear()
        self.radio_auto.setChecked(True)
        self.file_label.setText("")
        self.adjustSize()
        self.show()
        self.raise_()
        self.url_input.setFocus()

    def open_for_edit(self, site: dict[str, str], index: int) -> None:
        self._edit_index = index
        self._custom_icon_file = ""
        self._existing_icon_path = site.get("icon_path", "")
        self._title_lbl.setText("Edit Website")
        self.name_input.setText(site.get("name", ""))
        self.url_input.setText(site.get("url", ""))
        if self._existing_icon_path:
            self.radio_custom.setChecked(True)
            self.file_label.setText(Path(self._existing_icon_path).name)
        else:
            self.radio_auto.setChecked(True)
            self.file_label.setText("")
        self.adjustSize()
        self.show()
        self.raise_()
        self.name_input.setFocus()

    def _pick_icon_file(self) -> None:
        self.radio_custom.setChecked(True)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose Site Icon",
            "",
            "Icon Files (*.png *.svg *.ico *.jpg *.jpeg *.webp)",
        )
        if path:
            self._custom_icon_file = path
            self.file_label.setText(Path(path).name)
            self.adjustSize()

    def _on_save(self) -> None:
        raw_url = self.url_input.text().strip()
        if not raw_url:
            return
        if "://" not in raw_url:
            raw_url = f"https://{raw_url}"
        parsed = urlparse(raw_url)
        if not parsed.netloc:
            return
        name = self.name_input.text().strip()
        if not name:
            name = parsed.netloc.replace("www.", "").split(".")[0].capitalize()

        entry: dict[str, str] = {"name": name, "url": raw_url}
        if self.radio_custom.isChecked():
            if self._custom_icon_file:
                entry["icon_path"] = save_custom_favicon(self._custom_icon_file, name)
            elif self._existing_icon_path:
                entry["icon_path"] = self._existing_icon_path

        self.hide()
        self.site_saved.emit(entry, self._edit_index)


class FloatingToolbar(QFrame):
    """Right-side 50px Light-first floating dock with qtawesome icons & left flyouts."""

    tool_selected = Signal(str)
    shape_selected = Signal(str)
    redact_mode_selected = Signal(str)
    fill_mode_changed = Signal(str)
    undo_clicked = Signal()
    redo_clicked = Signal()
    clear_clicked = Signal()
    crop_clicked = Signal()
    copy_clicked = Signal()
    save_clicked = Signal()
    autosave_toggled = Signal(bool)
    theme_toggled = Signal(bool)
    close_clicked = Signal()
    site_clicked = Signal(str)

    def __init__(
        self,
        config: ConfigManager,
        favicon_fetcher: FaviconFetcher,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("FloatingToolbar")
        _apply_panel_shadow(self)
        self.config = config
        self.favicon_fetcher = favicon_fetcher
        self.favicon_fetcher.favicon_ready.connect(self._on_favicon_ready)

        self._dark = config.get("theme", "light") == "dark"
        self._active_tool = str(config.get("last_tool", "pen"))
        self._active_brush = str(config.get("last_brush", "pen"))
        self._active_shape = str(config.get("last_shape", "rect"))
        self._active_redact = "blur"
        self._fill_mode = str(config.get("fill_mode", "none"))
        self._current_color = QColor(str(config.get("last_color", "#DC2626")))
        self._current_width = int(config.get("last_width", 4))
        self._drag_offset: QPoint | None = None
        self._custom_positioned = False

        self.setFixedWidth(50)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(6, 6, 6, 6)
        self._layout.setSpacing(2)

        # Tiny grip handle + dedicated Close (X) button at the very top
        self._drag_handle = QLabel("•••")
        self._drag_handle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drag_handle.setFixedHeight(10)
        self._drag_handle.setCursor(Qt.CursorShape.SizeAllCursor)
        self._drag_handle.setToolTip("Drag toolbar")
        self._layout.addWidget(self._drag_handle)

        self.close_btn = self._make_icon_btn("Close (Esc)")
        self.close_btn.setObjectName("CloseBtn")
        self.close_btn.clicked.connect(self.close_clicked.emit)
        self._layout.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self._div0 = self._make_divider()
        self._layout.addWidget(self._div0, 0, Qt.AlignmentFlag.AlignHCenter)

        # --- Group 1: Drawing ---
        self.brush_btn = self._make_icon_btn("Pen Tools (Click to choose 6 pen types)", checkable=True)
        self.brush_btn.clicked.connect(self._on_brush_clicked)
        self.brush_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.brush_btn.customContextMenuRequested.connect(lambda _p: self._open_brush_flyout())
        self._layout.addWidget(self.brush_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.shapes_btn = self._make_icon_btn("Shapes (Click to choose shape)", checkable=True)
        self.shapes_btn.clicked.connect(self._on_shapes_clicked)
        self.shapes_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.shapes_btn.customContextMenuRequested.connect(lambda _p: self._open_shapes_flyout())
        self._layout.addWidget(self.shapes_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.text_btn = self._make_icon_btn("Text Box (T)", checkable=True)
        self.text_btn.clicked.connect(lambda: self.set_active_tool("text", emit=True))
        self._layout.addWidget(self.text_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.redact_btn = self._make_icon_btn("Blur / Redact (Click again for mode)", checkable=True)
        self.redact_btn.clicked.connect(self._on_redact_clicked)
        self.redact_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.redact_btn.customContextMenuRequested.connect(lambda _p: self._open_redact_flyout())
        self._layout.addWidget(self.redact_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.eraser_btn = self._make_icon_btn("Eraser (7)", checkable=True)
        self.eraser_btn.clicked.connect(lambda: self.set_active_tool("eraser", emit=True))
        self._layout.addWidget(self.eraser_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.style_btn = self._make_icon_btn("Color & Stroke Size")
        self.style_btn.setIconSize(QSize(28, 22))
        self.style_btn.clicked.connect(self._toggle_style_popover)
        self._layout.addWidget(self.style_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self._div1 = self._make_divider()
        self._layout.addWidget(self._div1, 0, Qt.AlignmentFlag.AlignHCenter)

        # --- Group 2: Actions ---
        self.undo_btn = self._make_icon_btn("Undo (Ctrl+Z)")
        self.undo_btn.clicked.connect(self.undo_clicked.emit)
        self._layout.addWidget(self.undo_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.redo_btn = self._make_icon_btn("Redo (Ctrl+Y)")
        self.redo_btn.clicked.connect(self.redo_clicked.emit)
        self._layout.addWidget(self.redo_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.clear_btn = self._make_icon_btn("Clear All (C)")
        self.clear_btn.clicked.connect(self.clear_clicked.emit)
        self._layout.addWidget(self.clear_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.crop_btn = self._make_icon_btn("Region Crop & Copy", checkable=True)
        self.crop_btn.clicked.connect(self.crop_clicked.emit)
        self._layout.addWidget(self.crop_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.copy_btn = self._make_icon_btn("Copy Screen (Ctrl+C) | Right-click: Save / Auto-Save")
        self.copy_btn.clicked.connect(self.copy_clicked.emit)
        self.copy_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.copy_btn.customContextMenuRequested.connect(self._show_copy_menu)
        self._layout.addWidget(self.copy_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self._div2 = self._make_divider()
        self._layout.addWidget(self._div2, 0, Qt.AlignmentFlag.AlignHCenter)

        # --- Group 3: Web Dock + Theme ---
        self._sites_layout = QVBoxLayout()
        self._sites_layout.setContentsMargins(0, 0, 0, 0)
        self._sites_layout.setSpacing(2)
        self._layout.addLayout(self._sites_layout)
        self._site_buttons: list[tuple[dict[str, str], QToolButton]] = []

        self.add_site_btn = self._make_icon_btn("Add Website")
        self.add_site_btn.clicked.connect(self._open_add_site_popover)
        self._layout.addWidget(self.add_site_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self.theme_btn = self._make_icon_btn("Toggle Light / Dark Theme")
        self.theme_btn.clicked.connect(self._on_theme_clicked)
        self._layout.addWidget(self.theme_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        # Left-opening flyout panels
        self.brush_flyout = BrushFlyout(parent)
        self.shapes_flyout = ShapesFlyout(parent)
        self.redact_flyout = RedactFlyout(parent)
        self.style_popover = StylePopover(self.config, parent)
        self.site_editor = SiteEditorPopover(parent)

        self.brush_flyout.brush_selected.connect(self._on_brush_chosen)
        self.shapes_flyout.shape_selected.connect(self._on_shape_chosen)
        self.redact_flyout.mode_selected.connect(self._on_redact_chosen)
        self.style_popover.color_changed.connect(self._on_color_changed)
        self.style_popover.width_changed.connect(self._on_width_changed)
        self.style_popover.fill_mode_changed.connect(self._on_fill_mode_changed)
        self.site_editor.site_saved.connect(self._on_site_saved)

        self._rebuild_site_dock()
        self.set_active_tool(self._active_tool, emit=False)
        self.apply_theme(self._dark)
        self.adjustSize()

    def _make_icon_btn(self, tooltip: str, checkable: bool = False) -> QToolButton:
        btn = QToolButton()
        btn.setFixedSize(36, 28)
        btn.setIconSize(QSize(18, 18))
        btn.setCheckable(checkable)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _make_divider(self) -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setFixedWidth(28)
        return line

    def close_all_flyouts(self) -> None:
        self.brush_flyout.hide()
        self.shapes_flyout.hide()
        self.redact_flyout.hide()
        self.style_popover.hide()
        self.site_editor.hide()

    def any_flyout_visible(self) -> bool:
        return (
            self.brush_flyout.isVisible()
            or self.shapes_flyout.isVisible()
            or self.redact_flyout.isVisible()
            or self.style_popover.isVisible()
            or self.site_editor.isVisible()
        )

    def _position_flyout(self, panel: QWidget, anchor_btn: QWidget) -> None:
        panel.adjustSize()
        parent = self.parentWidget()
        max_h = parent.height() if parent else 768
        btn_y = self.y() + anchor_btn.y()
        x = max(12, self.x() - panel.width() - 10)
        y = max(12, min(btn_y, max_h - panel.height() - 12))
        panel.move(x, y)
        panel.show()
        panel.raise_()

    def _on_brush_clicked(self) -> None:
        if self._active_tool in BRUSH_LABEL_MAP:
            if self.brush_flyout.isVisible():
                self.brush_flyout.hide()
            else:
                self._open_brush_flyout()
        else:
            self.set_active_tool(self._active_brush, emit=True)
            self._open_brush_flyout()

    def _open_brush_flyout(self) -> None:
        was_open = self.brush_flyout.isVisible()
        self.close_all_flyouts()
        if not was_open:
            self.brush_flyout.set_active(self._active_brush)
            self._position_flyout(self.brush_flyout, self.brush_btn)

    def _on_brush_chosen(self, key: str) -> None:
        self._active_brush = key
        self.config.set("last_brush", key)
        self.set_active_tool(key, emit=True)

    def _on_shapes_clicked(self) -> None:
        if self._active_tool == "shape":
            if self.shapes_flyout.isVisible():
                self.shapes_flyout.hide()
            else:
                self._open_shapes_flyout()
        else:
            self.set_active_tool("shape", emit=True)
            self._open_shapes_flyout()

    def _open_shapes_flyout(self) -> None:
        was_open = self.shapes_flyout.isVisible()
        self.close_all_flyouts()
        if not was_open:
            self.shapes_flyout.set_active(self._active_shape)
            self._position_flyout(self.shapes_flyout, self.shapes_btn)

    def _on_shape_chosen(self, kind: str) -> None:
        self._active_shape = kind
        self.config.set("last_shape", kind)
        self.shape_selected.emit(kind)
        self.set_active_tool("shape", emit=True)

    def _on_redact_clicked(self) -> None:
        if self._active_tool == "redact":
            if self.redact_flyout.isVisible():
                self.redact_flyout.hide()
            else:
                self._open_redact_flyout()
        else:
            self.close_all_flyouts()
            self.set_active_tool("redact", emit=True)

    def _open_redact_flyout(self) -> None:
        was_open = self.redact_flyout.isVisible()
        self.close_all_flyouts()
        if not was_open:
            self.redact_flyout.set_active(self._active_redact)
            self._position_flyout(self.redact_flyout, self.redact_btn)

    def _on_redact_chosen(self, mode: str) -> None:
        self._active_redact = mode
        self.redact_mode_selected.emit(mode)
        self.set_active_tool("redact", emit=True)

    def _toggle_style_popover(self) -> None:
        was_open = self.style_popover.isVisible()
        self.close_all_flyouts()
        if not was_open:
            self.style_popover.set_state(self._current_color, self._current_width, self._fill_mode)
            self._position_flyout(self.style_popover, self.style_btn)

    def _open_add_site_popover(self) -> None:
        was_open = self.site_editor.isVisible()
        self.close_all_flyouts()
        if not was_open:
            self.site_editor.open_for_add()
            self._position_flyout(self.site_editor, self.add_site_btn)

    def _show_copy_menu(self) -> None:
        menu = QMenu(self)
        save_act = QAction("Save PNG & Copy", menu)
        save_act.triggered.connect(self.save_clicked.emit)
        menu.addAction(save_act)

        auto_act = QAction("Auto-Save on Copy / Close", menu)
        auto_act.setCheckable(True)
        auto_act.setChecked(bool(self.config.get("auto_save", True)))
        auto_act.triggered.connect(self.autosave_toggled.emit)
        menu.addAction(auto_act)
        menu.exec(QCursor.pos())

    def set_active_tool(self, tool: str, emit: bool = False) -> None:
        self._active_tool = tool
        is_brush = tool in BRUSH_LABEL_MAP
        if is_brush:
            self._active_brush = tool
            self.brush_flyout.set_active(tool)
        brush_label = BRUSH_LABEL_MAP.get(self._active_brush, "Pen")
        self.brush_btn.setToolTip(f"{brush_label} (Click to choose 6 pen types)")
        self.brush_btn.setChecked(is_brush)
        self.shapes_btn.setChecked(tool == "shape")
        self.text_btn.setChecked(tool == "text")
        self.redact_btn.setChecked(tool == "redact")
        self.eraser_btn.setChecked(tool == "eraser")
        self._refresh_icons()
        if emit:
            self.tool_selected.emit(tool)

    def set_crop_active(self, active: bool) -> None:
        self.crop_btn.setChecked(active)
        self._refresh_icons()

    def _on_color_changed(self, color: QColor) -> None:
        self._current_color = QColor(color)
        self.config.set("last_color", self._current_color.name())
        self._refresh_style_indicator()

    def _on_width_changed(self, width: int) -> None:
        self._current_width = width
        self.config.set("last_width", width)
        self._refresh_style_indicator()

    def _on_fill_mode_changed(self, mode: str) -> None:
        self._fill_mode = mode
        self.config.set("fill_mode", mode)
        self.fill_mode_changed.emit(mode)

    def _on_theme_clicked(self) -> None:
        self._dark = not self._dark
        self.apply_theme(self._dark)
        self.theme_toggled.emit(self._dark)

    def apply_theme(self, dark: bool) -> None:
        self._dark = dark
        t = _theme_tokens(dark)
        self.setStyleSheet(
            f"""
            QFrame#FloatingToolbar {{
                background-color: {t["bg"]};
                border: 1px solid {t["border"]};
                border-radius: 14px;
            }}
            QToolButton {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 8px;
                padding: 2px;
            }}
            QToolButton:hover {{
                background: {t["hover"]};
            }}
            QToolButton:checked {{
                background: {t["active_bg"]};
                border: 1px solid {t["active_border"]};
            }}
            QToolButton#CloseBtn:hover {{
                background: rgba(239, 68, 68, 32);
                border: 1px solid rgba(239, 68, 68, 90);
            }}
            """
        )
        self._drag_handle.setStyleSheet(
            f"color: {t['muted']}; font-size: 9px; letter-spacing: 1px; background: transparent;"
        )
        for div in (self._div0, self._div1, self._div2):
            div.setStyleSheet(f"background: {t['divider']};")

        self.brush_flyout.apply_theme(dark)
        self.shapes_flyout.apply_theme(dark)
        self.redact_flyout.apply_theme(dark)
        self.style_popover.apply_theme(dark)
        self.site_editor.apply_theme(dark)
        self._refresh_icons()
        self._refresh_site_icons()

    def _refresh_icons(self) -> None:
        t = _theme_tokens(self._dark)
        fg, active_fg = t["fg"], t["active_fg"]
        self.close_btn.setIcon(qta_icon("close", "#EF4444"))
        self.brush_btn.setIcon(
            qta_icon(self._active_brush, active_fg if self.brush_btn.isChecked() else fg)
        )
        shape_key = self._active_shape if self._active_shape in QTA_MAP else "shapes"
        self.shapes_btn.setIcon(
            qta_icon(shape_key, active_fg if self.shapes_btn.isChecked() else fg)
        )
        self.text_btn.setIcon(qta_icon("text", active_fg if self.text_btn.isChecked() else fg))
        redact_key = self._active_redact if self._active_redact in QTA_MAP else "pixelate"
        self.redact_btn.setIcon(
            qta_icon(redact_key, active_fg if self.redact_btn.isChecked() else fg)
        )
        self.eraser_btn.setIcon(qta_icon("eraser", active_fg if self.eraser_btn.isChecked() else fg))
        self.undo_btn.setIcon(qta_icon("undo", fg))
        self.redo_btn.setIcon(qta_icon("redo", fg))
        self.clear_btn.setIcon(qta_icon("clear", fg))
        self.crop_btn.setIcon(qta_icon("crop", active_fg if self.crop_btn.isChecked() else fg))
        self.copy_btn.setIcon(qta_icon("copy", fg))
        self.add_site_btn.setIcon(qta_icon("plus", fg))
        self.theme_btn.setIcon(qta_icon("sun" if self._dark else "moon", fg))
        self._refresh_style_indicator()

    def _refresh_style_indicator(self) -> None:
        t = _theme_tokens(self._dark)
        self.style_btn.setIcon(
            make_style_badge_icon(self._current_color, self._current_width, t["muted"], t["border"])
        )

    def _rebuild_site_dock(self) -> None:
        while self._sites_layout.count():
            item = self._sites_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._site_buttons.clear()

        sites = self.config.get("sites", [])
        for idx, site in enumerate(sites):
            name = site.get("name", "Site")
            url = site.get("url", "")
            if not url:
                continue
            btn = QToolButton()
            btn.setFixedSize(36, 28)
            btn.setIconSize(QSize(22, 22))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(f"{name} (Click: Copy & Open | Right-click: Edit / Remove)")
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.clicked.connect(partial(self.site_clicked.emit, url))
            btn.customContextMenuRequested.connect(partial(self._show_site_menu_at, idx))
            self._sites_layout.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
            self._site_buttons.append((site, btn))

            if not site.get("icon_path"):
                self.favicon_fetcher.fetch_async(url)

        self._refresh_site_icons()
        self.adjustSize()

    def _show_site_menu_at(self, index: int, _pos: QPoint) -> None:
        self._show_site_menu(index)

    def _refresh_site_icons(self) -> None:
        seen_hashes: set[str] = set()
        seen_sigs: list[tuple[int, ...]] = []
        for site, btn in self._site_buttons:
            icon_path = site.get("icon_path")
            if icon_path:
                loaded = _load_rounded_icon(Path(icon_path), 22)
                if loaded is not None:
                    btn.setIcon(loaded)
                    continue

            url = site.get("url", "")
            cached = get_cached_favicon(url)
            if cached is not None:
                digest = file_sha256(cached)
                sig = image_visual_signature(cached)
                is_dup = digest in seen_hashes or (
                    sig is not None and any(signatures_similar(sig, s) for s in seen_sigs)
                )
                if not is_dup:
                    seen_hashes.add(digest)
                    if sig is not None:
                        seen_sigs.append(sig)
                    loaded = _load_rounded_icon(cached, 22)
                    if loaded is not None:
                        btn.setIcon(loaded)
                        continue

            btn.setIcon(make_monogram_icon(site.get("name", ""), url))

    def _on_favicon_ready(self, _url: str, _path: str) -> None:
        self._refresh_site_icons()

    def _show_site_menu(self, index: int) -> None:
        sites = list(self.config.get("sites", []))
        if not (0 <= index < len(sites)):
            return
        site = sites[index]
        menu = QMenu(self)
        edit_act = QAction(f'Edit "{site.get("name", "Site")}"', menu)
        edit_act.triggered.connect(partial(self._open_edit_site, site, index))
        menu.addAction(edit_act)

        rem_act = QAction("Remove Site", menu)
        rem_act.triggered.connect(partial(self._remove_site, index))
        menu.addAction(rem_act)
        menu.exec(QCursor.pos())

    def _open_edit_site(self, site: dict[str, str], index: int) -> None:
        self.close_all_flyouts()
        self.site_editor.open_for_edit(site, index)
        anchor = self._site_buttons[index][1] if index < len(self._site_buttons) else self.add_site_btn
        self._position_flyout(self.site_editor, anchor)

    def _remove_site(self, index: int) -> None:
        sites = list(self.config.get("sites", []))
        if 0 <= index < len(sites):
            sites.pop(index)
            self.config.set("sites", sites)
            self._rebuild_site_dock()

    def _on_site_saved(self, entry: dict[str, str], edit_index: int) -> None:
        sites = list(self.config.get("sites", []))
        if 0 <= edit_index < len(sites):
            sites[edit_index] = entry
        else:
            sites.append(entry)
        self.config.set("sites", sites)
        self._rebuild_site_dock()

    def position_default(self, parent_rect: QRect) -> None:
        self.adjustSize()
        x = parent_rect.width() - self.width() - 12
        usable_top = 24
        usable_bottom = parent_rect.height() - 48
        center_y = (usable_top + usable_bottom - self.height()) // 2
        y = max(12, min(center_y, parent_rect.height() - self.height() - 12))
        self.move(x, y)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 18:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            parent = self.parentWidget()
            if parent is not None:
                new_pos.setX(max(0, min(new_pos.x(), parent.width() - self.width())))
                new_pos.setY(max(0, min(new_pos.y(), parent.height() - self.height())))
            self.move(new_pos)
            self._custom_positioned = True
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)
