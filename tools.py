"""Drawing engines (Pen, Sketch, Highlighter, Glow, Pulse Glow, Laser, Text, Redact)."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from PIL import Image, ImageFilter
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen

from shapes import RecognizedShape, draw_recognized_shape

TOOL_PEN = "pen"
TOOL_SKETCH = "sketch"
TOOL_HIGHLIGHTER = "highlighter"
TOOL_GLOW = "glow"
TOOL_PULSE_GLOW = "pulse_glow"
TOOL_LASER = "laser"
TOOL_ERASER = "eraser"
TOOL_SHAPE = "shape"
TOOL_TEXT = "text"
TOOL_REDACT = "redact"

REDACT_BLUR = "blur"
REDACT_PIXELATE = "pixelate"
REDACT_SOLID = "solid"

BRUSH_TOOL_NAMES = {
    TOOL_PEN,
    TOOL_SKETCH,
    TOOL_HIGHLIGHTER,
    TOOL_GLOW,
    TOOL_PULSE_GLOW,
    TOOL_LASER,
}
DRAWING_TOOLS = {TOOL_PEN, TOOL_SKETCH, TOOL_HIGHLIGHTER, TOOL_GLOW, TOOL_PULSE_GLOW}
SNAP_CAPABLE_TOOLS = {TOOL_PEN, TOOL_HIGHLIGHTER, TOOL_GLOW, TOOL_PULSE_GLOW}


def stroke_width_to_font_size(width: float) -> int:
    """Map stroke width (1-40px) smoothly to font pixel size (12-60px)."""
    w = max(1.0, min(40.0, float(width)))
    return round(12.0 + (w - 1.0) * (48.0 / 39.0))


def build_bezier_path(points: list[QPointF]) -> QPainterPath:
    """Build a smooth quadratic Bezier QPainterPath from raw pointer points."""
    path = QPainterPath()
    if not points:
        return path
    path.moveTo(points[0])
    if len(points) == 1:
        return path
    if len(points) == 2:
        path.lineTo(points[1])
        return path

    for i in range(1, len(points) - 1):
        mid = QPointF(
            (points[i].x() + points[i + 1].x()) * 0.5,
            (points[i].y() + points[i + 1].y()) * 0.5,
        )
        path.quadTo(points[i], mid)
    path.lineTo(points[-1])
    return path


def _dist_point_to_segment(p: QPointF, a: QPointF, b: QPointF) -> float:
    dx = b.x() - a.x()
    dy = b.y() - a.y()
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-6:
        return math.hypot(p.x() - a.x(), p.y() - a.y())
    t = max(0.0, min(1.0, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / len_sq))
    proj_x = a.x() + t * dx
    proj_y = a.y() + t * dy
    return math.hypot(p.x() - proj_x, p.y() - proj_y)


def _pulse_wave(now: float, phase_offset: float = 0.0) -> float:
    """Smooth 0..1 sine wave with ~1.8s period for Pulse Glow animation."""
    omega = (2.0 * math.pi) / 1.8
    return 0.5 + 0.5 * math.sin(now * omega + phase_offset)


@dataclass
class Stroke:
    """A single committed or in-progress vector stroke."""

    tool: str
    color: QColor
    width: float
    points: list[QPointF] = field(default_factory=list)
    shape: RecognizedShape | None = None
    seed: int = field(default_factory=lambda: random.randint(1, 1_000_000))

    def bounding_rect(self) -> QRectF:
        if self.shape is not None:
            pad = self.width * 2.5
            return self.shape.bounding_rect().adjusted(-pad, -pad, pad, pad)
        if not self.points:
            return QRectF()
        xs = [p.x() for p in self.points]
        ys = [p.y() for p in self.points]
        pad = self.width * 2.5
        return QRectF(
            min(xs) - pad,
            min(ys) - pad,
            (max(xs) - min(xs)) + 2 * pad,
            (max(ys) - min(ys)) + 2 * pad,
        )

    def hit_test(self, pt: QPointF, eraser_radius: float) -> bool:
        """Return True if eraser at pt intersects this stroke."""
        tol = eraser_radius + self.width * 0.5
        if self.shape is not None:
            return self.shape.hit_test(pt, tol)
        if not self.points:
            return False
        if not self.bounding_rect().adjusted(-eraser_radius, -eraser_radius, eraser_radius, eraser_radius).contains(pt):
            return False
        if len(self.points) == 1:
            return math.hypot(pt.x() - self.points[0].x(), pt.y() - self.points[0].y()) <= tol
        for i in range(len(self.points) - 1):
            if _dist_point_to_segment(pt, self.points[i], self.points[i + 1]) <= tol:
                return True
        return False

    def draw(
        self,
        painter: QPainter,
        pulse_time: float | None = None,
        force_peak: bool = False,
    ) -> None:
        """Render this stroke onto painter."""
        now = time.monotonic() if pulse_time is None else pulse_time
        pulse_val = 1.0 if force_peak else _pulse_wave(now, (self.seed % 628) * 0.01)

        if self.shape is not None:
            eff_width = self.width * 2.2 if self.tool == TOOL_HIGHLIGHTER else self.width
            draw_recognized_shape(
                painter, self.shape, self.tool, self.color, eff_width, pulse_val=pulse_val
            )
            return

        if not self.points:
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        total_len = sum(
            math.hypot(
                self.points[i + 1].x() - self.points[i].x(),
                self.points[i + 1].y() - self.points[i].y(),
            )
            for i in range(len(self.points) - 1)
        )
        if len(self.points) == 1 or total_len < 3.0:
            self._draw_dot(painter, self.points[0], pulse_val)
            painter.restore()
            return

        path = build_bezier_path(self.points)

        if self.tool == TOOL_PEN:
            pen = QPen(
                self.color,
                self.width,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(pen)
            painter.drawPath(path)

        elif self.tool == TOOL_HIGHLIGHTER:
            hl_color = QColor(self.color)
            hl_color.setAlpha(92)
            hl_width = max(self.width * 2.2, 12.0)
            pen = QPen(
                hl_color,
                hl_width,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(pen)
            painter.drawPath(path)

        elif self.tool == TOOL_GLOW:
            for mult, alpha in ((3.0, 38), (2.1, 78), (1.45, 130)):
                glow_c = QColor(self.color)
                glow_c.setAlpha(alpha)
                glow_pen = QPen(
                    glow_c,
                    self.width * mult,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
                painter.setPen(glow_pen)
                painter.drawPath(path)

            core_c = QColor(self.color).lighter(170)
            core_c.setAlpha(248)
            core_pen = QPen(
                core_c,
                max(1.5, self.width * 0.65),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(core_pen)
            painter.drawPath(path)

        elif self.tool == TOOL_PULSE_GLOW:
            self._draw_pulse_glow(painter, path, now, force_peak)

        elif self.tool == TOOL_SKETCH:
            self._draw_sketch(painter, path)

        painter.restore()

    def _draw_dot(self, painter: QPainter, pt: QPointF, pulse_val: float = 1.0) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        if self.tool == TOOL_GLOW:
            w = max(2.0, float(self.width))
            # 4 concentric anti-aliased ellipses: wide outer, mid, tight, bright core
            for diam_mult, alpha in ((3.8, 41), (2.4, 77), (1.5, 140)):
                halo = QColor(self.color)
                halo.setAlpha(alpha)
                painter.setBrush(halo)
                r = (w * diam_mult) * 0.5
                painter.drawEllipse(pt, r, r)
            core = QColor(self.color).lighter(175)
            core.setAlpha(250)
            painter.setBrush(core)
            core_r = max(1.5, (w * 0.9) * 0.5)
            painter.drawEllipse(pt, core_r, core_r)
            return

        if self.tool == TOOL_PULSE_GLOW:
            w = max(2.5, float(self.width))
            outer_diam = w * (1.8 + 2.0 * pulse_val)
            mid_diam = w * (1.35 + 0.95 * pulse_val)
            outer_alpha = int((0.14 + 0.78 * pulse_val) * 255 * 0.42)
            mid_alpha = int((0.24 + 0.68 * pulse_val) * 255 * 0.65)
            for diam, alpha in ((outer_diam, outer_alpha), (mid_diam, mid_alpha)):
                halo = QColor(self.color)
                halo.setAlpha(max(12, min(255, alpha)))
                painter.setBrush(halo)
                painter.drawEllipse(pt, diam * 0.5, diam * 0.5)
            core = QColor(self.color).lighter(150 + int(30 * pulse_val))
            core.setAlpha(int(215 + 40 * pulse_val))
            painter.setBrush(core)
            core_r = max(1.6, w * 0.48)
            painter.drawEllipse(pt, core_r, core_r)
            return

        if self.tool == TOOL_SKETCH:
            base_c = QColor(self.color)
            base_c.setAlpha(155)
            painter.setBrush(base_c)
            painter.drawEllipse(pt, max(1.0, self.width * 0.45), max(1.0, self.width * 0.45))
            rng = random.Random(self.seed)
            grain_c = QColor(self.color)
            grain_c.setAlpha(115)
            painter.setBrush(grain_c)
            spread = max(1.2, self.width * 0.5)
            dot_r = max(0.7, min(1.8, self.width * 0.22))
            for _ in range(5):
                px = pt.x() + rng.uniform(-spread, spread)
                py = pt.y() + rng.uniform(-spread, spread)
                painter.drawEllipse(QPointF(px, py), dot_r, dot_r)
            return

        c = QColor(self.color)
        w = self.width
        if self.tool == TOOL_HIGHLIGHTER:
            c.setAlpha(92)
            w = max(w * 2.2, 12.0)
        painter.setBrush(c)
        painter.drawEllipse(pt, w * 0.5, w * 0.5)

    def _draw_pulse_glow(
        self,
        painter: QPainter,
        path: QPainterPath,
        now: float,
        force_peak: bool,
    ) -> None:
        """Render breathing neon stroke with subtle shimmer offset along stroke distance."""
        w = max(2.0, float(self.width))
        if force_peak:
            # Peak bright phase for crisp exports
            for mult, alpha in ((3.8, 115), (2.3, 185)):
                c = QColor(self.color)
                c.setAlpha(alpha)
                painter.setPen(
                    QPen(c, w * mult, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                )
                painter.drawPath(path)
            core = QColor(self.color).lighter(175)
            core.setAlpha(252)
            painter.setPen(
                QPen(core, max(1.6, w * 0.68), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            )
            painter.drawPath(path)
            return

        # Sample points along Bezier path for organic distance-shifted shimmer
        total_len = path.length()
        if total_len < 1.0:
            return
        step = max(8.0, min(18.0, total_len / 12.0))
        n_segs = max(1, min(140, int(math.ceil(total_len / step))))
        pts = [path.pointAtPercent(i / n_segs) for i in range(n_segs + 1)]
        seed_phase = (self.seed % 628) * 0.01

        # Pass 1: Outer breathing halo (alpha 0.14..0.92 scaled for translucent glow, radius 1.8x..3.8x)
        for i in range(len(pts) - 1):
            frac = i / max(1, len(pts) - 1)
            dist = frac * total_len
            pv = _pulse_wave(now, seed_phase - dist * 0.015)
            outer_w = w * (1.8 + 2.0 * pv)
            outer_a = int((0.14 + 0.78 * pv) * 255 * 0.45)
            c = QColor(self.color)
            c.setAlpha(max(12, min(235, outer_a)))
            painter.setPen(QPen(c, outer_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(pts[i], pts[i + 1])

        # Pass 2: Mid glowing aura
        for i in range(len(pts) - 1):
            frac = i / max(1, len(pts) - 1)
            dist = frac * total_len
            pv = _pulse_wave(now, seed_phase - dist * 0.015)
            mid_w = w * (1.25 + 0.9 * pv)
            mid_a = int((0.25 + 0.65 * pv) * 255 * 0.68)
            c = QColor(self.color).lighter(120)
            c.setAlpha(max(24, min(245, mid_a)))
            painter.setPen(QPen(c, mid_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(pts[i], pts[i + 1])

        # Pass 3: Crisp luminous core
        base_pv = _pulse_wave(now, seed_phase)
        core_c = QColor(self.color).lighter(150 + int(30 * base_pv))
        core_c.setAlpha(int(215 + 40 * base_pv))
        painter.setPen(
            QPen(core_c, max(1.6, w * 0.62), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        )
        painter.drawPath(path)

    def _draw_sketch(self, painter: QPainter, path: QPainterPath) -> None:
        """Render textured fine-grain pencil stroke."""
        base_c = QColor(self.color)
        base_c.setAlpha(155)
        base_pen = QPen(
            base_c,
            max(1.0, self.width * 0.85),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(base_pen)
        painter.drawPath(path)

        rng = random.Random(self.seed)
        grain_c = QColor(self.color)
        grain_c.setAlpha(110)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grain_c)

        spread = max(1.2, self.width * 0.55)
        dot_r = max(0.7, min(1.8, self.width * 0.22))
        for i in range(len(self.points) - 1):
            a = self.points[i]
            b = self.points[i + 1]
            dist = math.hypot(b.x() - a.x(), b.y() - a.y())
            steps = max(1, int(dist / 3.0))
            for s in range(steps):
                t = s / steps
                px = a.x() + (b.x() - a.x()) * t + rng.uniform(-spread, spread)
                py = a.y() + (b.y() - a.y()) * t + rng.uniform(-spread, spread)
                painter.drawEllipse(QPointF(px, py), dot_r, dot_r)


@dataclass
class _LaserPoint:
    pos: QPointF
    ts: float


@dataclass
class _LaserStroke:
    color: QColor
    width: float
    points: list[_LaserPoint] = field(default_factory=list)
    had_drag: bool = False

    def is_tap(self) -> bool:
        if self.had_drag or len(self.points) >= 2:
            total = sum(
                math.hypot(
                    self.points[i + 1].pos.x() - self.points[i].pos.x(),
                    self.points[i + 1].pos.y() - self.points[i].pos.y(),
                )
                for i in range(len(self.points) - 1)
            )
            if total >= 2.0:
                return False
        return not self.had_drag


class LaserTrail:
    """Ephemeral continuous glowing laser trail (0.50s hold + 1.20s smooth fade, 1.0s tap)."""

    HOLD_SEC = 0.50
    FADE_SEC = 1.20
    DRAG_LIFETIME_SEC = HOLD_SEC + FADE_SEC  # 1.70s
    TAP_LIFETIME_SEC = 1.00

    def __init__(self) -> None:
        self.strokes: list[_LaserStroke] = []
        self._active: _LaserStroke | None = None

    def has_active(self) -> bool:
        return bool(self.strokes)

    def start_stroke(self, pt: QPointF, color: QColor, width: float) -> None:
        stroke = _LaserStroke(
            color=QColor(color),
            width=max(3.0, float(width)),
            points=[_LaserPoint(QPointF(pt), time.monotonic())],
        )
        self.strokes.append(stroke)
        self._active = stroke

    def add_point(self, pt: QPointF, color: QColor, width: float) -> None:
        now = time.monotonic()
        if self._active is None:
            self.start_stroke(pt, color, width)
            return
        pts = self._active.points
        if not pts:
            pts.append(_LaserPoint(QPointF(pt), now))
            return
        last = pts[-1]
        dist = math.hypot(pt.x() - last.pos.x(), pt.y() - last.pos.y())
        if dist < 1.2:
            return
        self._active.had_drag = True
        if dist > 12.0:
            steps = min(16, int(dist // 8.0))
            for s in range(1, steps):
                t = s / steps
                interp = QPointF(
                    last.pos.x() + (pt.x() - last.pos.x()) * t,
                    last.pos.y() + (pt.y() - last.pos.y()) * t,
                )
                interp_ts = last.ts + (now - last.ts) * t
                pts.append(_LaserPoint(interp, interp_ts))
        pts.append(_LaserPoint(QPointF(pt), now))

    def end_stroke(
        self,
        pt: QPointF | None = None,
        color: QColor | None = None,
        width: float | None = None,
    ) -> None:
        if pt is not None and color is not None and width is not None and self._active is not None:
            self.add_point(pt, color, width)
        self._active = None

    def prune(self, now: float | None = None) -> bool:
        """Remove expired samples in-place without detaching _active. Returns True if active."""
        cur = time.monotonic() if now is None else now
        kept_strokes: list[_LaserStroke] = []
        for stroke in self.strokes:
            life = self.TAP_LIFETIME_SEC if stroke.is_tap() else self.DRAG_LIFETIME_SEC
            cutoff = cur - life
            stroke.points = [p for p in stroke.points if p.ts >= cutoff]
            if stroke.points:
                kept_strokes.append(stroke)
        self.strokes = kept_strokes
        if self._active is not None and self._active not in self.strokes:
            self._active = None
        return bool(self.strokes)

    def clear(self) -> None:
        self.strokes.clear()
        self._active = None

    def _fade_and_taper(self, age: float) -> tuple[float, float]:
        if age <= self.HOLD_SEC:
            return 1.0, 1.0
        t = min(1.0, max(0.0, (age - self.HOLD_SEC) / self.FADE_SEC))
        fade = (1.0 - t) ** 1.35
        taper = 0.25 + 0.75 * (1.0 - t)
        return fade, taper

    def draw(self, painter: QPainter, now: float | None = None) -> None:
        """Render true continuous glowing laser strokes (and tap dots for single clicks)."""
        if not self.strokes:
            return
        cur = time.monotonic() if now is None else now
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        for stroke in self.strokes:
            pts = stroke.points
            if not pts:
                continue
            col = stroke.color
            w = stroke.width

            if stroke.is_tap() or len(pts) < 2:
                p0 = pts[0]
                age = cur - p0.ts
                life_ratio = max(0.0, 1.0 - age / self.TAP_LIFETIME_SEC)
                if life_ratio > 0.01:
                    pulse = 0.85 + 0.15 * math.sin(age * 10.0)
                    decay = (life_ratio ** 1.2) * pulse
                    painter.setPen(Qt.PenStyle.NoPen)
                    for mult, base_a in ((3.2, 115), (2.0, 185)):
                        glow = QColor(col)
                        glow.setAlpha(max(0, min(255, int(base_a * decay))))
                        painter.setBrush(glow)
                        r = w * mult * 0.5 * (0.7 + 0.3 * life_ratio)
                        painter.drawEllipse(p0.pos, r, r)
                    core = QColor(
                        min(255, col.red() + 145),
                        min(255, col.green() + 145),
                        min(255, col.blue() + 145),
                        max(0, min(255, int(248 * decay))),
                    )
                    painter.setBrush(core)
                    cr = max(1.8, w * 0.48 * (0.7 + 0.3 * life_ratio))
                    painter.drawEllipse(p0.pos, cr, cr)
                continue

            # Bucket consecutive segments by quantized fade so paths stay smooth with zero joint blobs
            buckets: list[tuple[float, float, list[QPointF]]] = []
            for i in range(len(pts) - 1):
                a = pts[i]
                b = pts[i + 1]
                age = cur - (a.ts + b.ts) * 0.5
                fade, taper = self._fade_and_taper(age)
                if fade <= 0.015:
                    continue
                q_fade = 1.0 if fade >= 0.99 else round(fade * 10.0) / 10.0
                q_taper = 1.0 if taper >= 0.99 else round(taper * 10.0) / 10.0
                if buckets and buckets[-1][0] == q_fade and buckets[-1][1] == q_taper:
                    buckets[-1][2].append(b.pos)
                else:
                    buckets.append((q_fade, q_taper, [a.pos, b.pos]))

            if not buckets:
                continue

            n_buckets = len(buckets)
            for idx, (fade, taper, b_pts) in enumerate(buckets):
                path = build_bezier_path(b_pts)
                cap = (
                    Qt.PenCapStyle.RoundCap
                    if (n_buckets == 1 or idx == 0 or idx == n_buckets - 1)
                    else Qt.PenCapStyle.FlatCap
                )

                # Pass 1: Wide soft outer halo
                outer_c = QColor(col)
                outer_c.setAlpha(max(4, min(255, int(135 * fade))))
                painter.setPen(
                    QPen(outer_c, max(1.8, w * 2.7 * taper), Qt.PenStyle.SolidLine, cap, Qt.PenJoinStyle.RoundJoin)
                )
                painter.drawPath(path)

                # Pass 2: Mid colored glow
                mid_c = QColor(col).lighter(120)
                mid_c.setAlpha(max(6, min(255, int(205 * fade))))
                painter.setPen(
                    QPen(mid_c, max(1.4, w * 1.55 * taper), Qt.PenStyle.SolidLine, cap, Qt.PenJoinStyle.RoundJoin)
                )
                painter.drawPath(path)

                # Pass 3: Tinted near-white crisp inner core (pops on both white and dark screens)
                core_c = QColor(
                    min(255, col.red() + 145),
                    min(255, col.green() + 145),
                    min(255, col.blue() + 145),
                    max(8, min(255, int(248 * fade))),
                )
                painter.setPen(
                    QPen(core_c, max(1.3, w * 0.65 * taper), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                )
                painter.drawPath(path)

        painter.restore()


@dataclass
class TextItem:
    """Committed multi-line text annotation rendered via QPainter."""

    text: str
    pos: QPointF
    color: QColor
    font_size: int
    fill_mode: str = "none"

    def _font(self) -> QFont:
        f = QFont("Segoe UI")
        f.setPixelSize(max(12, self.font_size))
        return f

    def bounding_rect(self) -> QRectF:
        fm = QFontMetrics(self._font())
        raw_rect = fm.boundingRect(
            QRect(0, 0, 2400, 2400),
            Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft,
            self.text or " ",
        )
        pad_x = max(6.0, self.font_size * 0.35)
        pad_y = max(4.0, self.font_size * 0.22)
        return QRectF(
            self.pos.x(),
            self.pos.y(),
            raw_rect.width() + pad_x * 2.0,
            raw_rect.height() + pad_y * 2.0,
        )

    def hit_test(self, pt: QPointF, eraser_radius: float) -> bool:
        return self.bounding_rect().adjusted(
            -eraser_radius, -eraser_radius, eraser_radius, eraser_radius
        ).contains(pt)

    def draw(self, painter: QPainter) -> None:
        if not self.text.strip():
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        font = self._font()
        painter.setFont(font)
        box = self.bounding_rect()
        pad_x = max(6.0, self.font_size * 0.35)
        pad_y = max(4.0, self.font_size * 0.22)

        text_color = QColor(self.color)
        if self.fill_mode == "translucent":
            bg = QColor(self.color)
            bg.setAlpha(48)
            border = QColor(self.color)
            border.setAlpha(95)
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(bg)
            painter.drawRoundedRect(box, 6.0, 6.0)
        elif self.fill_mode == "solid":
            bg = QColor(self.color)
            bg.setAlpha(255)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(box, 6.0, 6.0)
            lum = 0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()
            text_color = QColor("#09090B") if lum >= 150 else QColor("#FAFAFA")

        text_rect = box.adjusted(pad_x, pad_y, -pad_x, -pad_y)
        painter.setPen(text_color)
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            self.text,
        )
        painter.restore()


@dataclass
class RedactItem:
    """Committed blur, pixelate, or solid redaction patch."""

    rect: QRectF
    patch: QImage

    def hit_test(self, pt: QPointF, eraser_radius: float) -> bool:
        return self.rect.adjusted(
            -eraser_radius, -eraser_radius, eraser_radius, eraser_radius
        ).contains(pt)

    def draw(self, painter: QPainter) -> None:
        if not self.patch.isNull():
            painter.drawImage(self.rect.topLeft(), self.patch)


def create_redact_patch(
    source_image: QImage,
    logical_rect: QRectF,
    dpr: float,
    mode: str,
    width: float,
    color: QColor,
) -> QImage:
    """Create a DPI-accurate blurred, pixelated, or solid QImage patch from source_image."""
    phys_rect = QRect(
        round(logical_rect.x() * dpr),
        round(logical_rect.y() * dpr),
        round(logical_rect.width() * dpr),
        round(logical_rect.height() * dpr),
    ).intersected(source_image.rect())

    if phys_rect.isEmpty():
        return QImage()

    if mode == REDACT_SOLID:
        solid = QImage(phys_rect.size(), QImage.Format.Format_ARGB32_Premultiplied)
        solid.fill(color)
        solid.setDevicePixelRatio(dpr)
        return solid

    cropped = source_image.copy(phys_rect).convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = cropped.width(), cropped.height()
    if w <= 0 or h <= 0:
        return QImage()

    raw_bytes = bytes(cropped.constBits())
    pil_img = Image.frombytes("RGBA", (w, h), raw_bytes, "raw", "RGBA", cropped.bytesPerLine())

    if mode == REDACT_BLUR:
        radius = max(2.0, float(width) * 0.85 * dpr)
        pil_img = pil_img.filter(ImageFilter.GaussianBlur(radius=radius))
    else:
        block = max(4, int(round(max(4.0, float(width) * 0.75) * dpr)))
        sw = max(1, w // block)
        sh = max(1, h // block)
        pil_img = pil_img.resize((sw, sh), Image.Resampling.NEAREST).resize(
            (w, h), Image.Resampling.NEAREST
        )

    out_bytes = pil_img.tobytes("raw", "RGBA")
    out_qimg = QImage(out_bytes, w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
    out_qimg.setDevicePixelRatio(dpr)
    return out_qimg
