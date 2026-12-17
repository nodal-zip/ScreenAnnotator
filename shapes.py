"""Hold-to-snap auto-shape recognizer, inbuilt geometric shapes, and fill rendering."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF

ShapeKind = Literal[
    "line",
    "arrow",
    "rect",
    "rounded_rect",
    "ellipse",
    "circle",
    "triangle",
    "diamond",
    "callout",
    "quad",
]
FillMode = Literal["none", "translucent", "solid"]

INBUILT_SHAPES: list[tuple[str, str]] = [
    ("line", "Line"),
    ("arrow", "Arrow"),
    ("rect", "Rectangle"),
    ("rounded_rect", "Rounded Rectangle"),
    ("ellipse", "Circle / Ellipse"),
    ("triangle", "Triangle"),
    ("diamond", "Diamond"),
    ("callout", "Callout / Speech Box"),
]


@dataclass
class RecognizedShape:
    """Represents a snapped or inbuilt geometric shape."""

    kind: ShapeKind
    points: list[QPointF] = field(default_factory=list)
    rect: QRectF = field(default_factory=QRectF)
    fill_mode: str = "none"  # "none" | "translucent" | "solid"

    @property
    def filled(self) -> bool:
        return self.fill_mode in ("translucent", "solid")

    def is_closed(self) -> bool:
        return self.kind in (
            "rect",
            "rounded_rect",
            "ellipse",
            "circle",
            "triangle",
            "diamond",
            "callout",
            "quad",
        )

    def bounding_rect(self) -> QRectF:
        if self.kind in ("rect", "rounded_rect", "ellipse", "circle", "callout"):
            if self.kind == "callout":
                tail_h = max(10.0, min(22.0, self.rect.height() * 0.22))
                return self.rect.adjusted(0, 0, 0, tail_h)
            return self.rect
        if not self.points:
            return QRectF()
        xs = [p.x() for p in self.points]
        ys = [p.y() for p in self.points]
        return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    def hit_test(self, pt: QPointF, tolerance: float) -> bool:
        """Return True if pt is within tolerance of this shape's outline or interior (if filled)."""
        br = self.bounding_rect().adjusted(-tolerance, -tolerance, tolerance, tolerance)
        if not br.contains(pt):
            return False

        if self.filled and self.is_closed():
            if self.kind in ("ellipse", "circle"):
                rx = max(self.rect.width() / 2.0, 1.0)
                ry = max(self.rect.height() / 2.0, 1.0)
                c = self.rect.center()
                if ((pt.x() - c.x()) / rx) ** 2 + ((pt.y() - c.y()) / ry) ** 2 <= 1.05:
                    return True
            elif self.kind in ("rect", "rounded_rect", "callout"):
                if br.contains(pt):
                    return True
            elif self.kind in ("triangle", "diamond", "quad") and len(self.points) >= 3:
                if QPolygonF(self.points).containsPoint(pt, Qt.FillRule.OddEvenFill):
                    return True

        if self.kind in ("line", "arrow") and len(self.points) >= 2:
            return _dist_point_to_segment(pt, self.points[0], self.points[1]) <= tolerance

        if self.kind in ("rect", "rounded_rect", "callout"):
            tl, tr = self.rect.topLeft(), self.rect.topRight()
            br_p, bl = self.rect.bottomRight(), self.rect.bottomLeft()
            edges = [(tl, tr), (tr, br_p), (br_p, bl), (bl, tl)]
            return any(_dist_point_to_segment(pt, a, b) <= tolerance for a, b in edges)

        if self.kind in ("triangle", "diamond", "quad") and len(self.points) >= 3:
            n = len(self.points)
            return any(
                _dist_point_to_segment(pt, self.points[i], self.points[(i + 1) % n]) <= tolerance
                for i in range(n)
            )

        if self.kind in ("ellipse", "circle"):
            rx = max(self.rect.width() / 2.0, 1.0)
            ry = max(self.rect.height() / 2.0, 1.0)
            c = self.rect.center()
            norm_d = math.hypot((pt.x() - c.x()) / rx, (pt.y() - c.y()) / ry)
            avg_r = (rx + ry) / 2.0
            return abs(norm_d - 1.0) * avg_r <= tolerance + 4.0

        return False


def build_inbuilt_shape(
    kind: str,
    start: QPointF,
    end: QPointF,
    shift_held: bool = False,
    fill_mode: str = "none",
) -> RecognizedShape:
    """Build a live-preview or final RecognizedShape from a drag gesture."""
    if kind in ("line", "arrow"):
        p1 = QPointF(end)
        if shift_held:
            dx = end.x() - start.x()
            dy = end.y() - start.y()
            length = math.hypot(dx, dy)
            if length > 1e-3:
                angle = math.atan2(dy, dx)
                snapped = round(angle / (math.pi / 4.0)) * (math.pi / 4.0)
                p1 = QPointF(
                    start.x() + length * math.cos(snapped),
                    start.y() + length * math.sin(snapped),
                )
        return RecognizedShape(kind=kind, points=[start, p1], fill_mode="none")

    dx = end.x() - start.x()
    dy = end.y() - start.y()
    if shift_held:
        side = max(abs(dx), abs(dy))
        dx = math.copysign(side, dx) if dx != 0 else side
        dy = math.copysign(side, dy) if dy != 0 else side
    adj_end = QPointF(start.x() + dx, start.y() + dy)
    rect = QRectF(start, adj_end).normalized()

    if kind == "triangle":
        pts = [
            QPointF(rect.center().x(), rect.top()),
            rect.bottomRight(),
            rect.bottomLeft(),
        ]
        return RecognizedShape(kind="triangle", points=pts, fill_mode=fill_mode)

    if kind == "diamond":
        pts = [
            QPointF(rect.center().x(), rect.top()),
            QPointF(rect.right(), rect.center().y()),
            QPointF(rect.center().x(), rect.bottom()),
            QPointF(rect.left(), rect.center().y()),
        ]
        return RecognizedShape(kind="diamond", points=pts, fill_mode=fill_mode)

    return RecognizedShape(kind=kind, rect=rect, fill_mode=fill_mode)  # type: ignore[arg-type]


def _dist(a: QPointF, b: QPointF) -> float:
    return math.hypot(a.x() - b.x(), a.y() - b.y())


def _dist_point_to_segment(p: QPointF, a: QPointF, b: QPointF) -> float:
    dx = b.x() - a.x()
    dy = b.y() - a.y()
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-6:
        return _dist(p, a)
    t = max(0.0, min(1.0, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / len_sq))
    return _dist(p, QPointF(a.x() + t * dx, a.y() + t * dy))


def _resample(points: list[QPointF], n: int = 64) -> list[QPointF]:
    if len(points) < 2:
        return list(points)
    total = sum(_dist(points[i], points[i + 1]) for i in range(len(points) - 1))
    if total < 1e-3:
        return list(points)

    step = total / (n - 1)
    result = [points[0]]
    accum = 0.0
    src = list(points)
    i = 0
    while i < len(src) - 1:
        d = _dist(src[i], src[i + 1])
        if accum + d >= step:
            ratio = (step - accum) / max(d, 1e-6)
            new_pt = QPointF(
                src[i].x() + ratio * (src[i + 1].x() - src[i].x()),
                src[i].y() + ratio * (src[i + 1].y() - src[i].y()),
            )
            result.append(new_pt)
            src.insert(i + 1, new_pt)
            accum = 0.0
            i += 1
        else:
            accum += d
            i += 1
    while len(result) < n:
        result.append(points[-1])
    return result[:n]


def _rdp(points: list[QPointF], epsilon: float) -> list[QPointF]:
    if len(points) < 3:
        return list(points)
    start, end = points[0], points[-1]
    max_d = -1.0
    idx = 0
    for i in range(1, len(points) - 1):
        d = _dist_point_to_segment(points[i], start, end)
        if d > max_d:
            max_d = d
            idx = i
    if max_d > epsilon:
        left = _rdp(points[: idx + 1], epsilon)
        right = _rdp(points[idx:], epsilon)
        return left[:-1] + right
    return [start, end]


def _polygon_area(pts: list[QPointF]) -> float:
    n = len(pts)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += pts[i].x() * pts[j].y() - pts[j].x() * pts[i].y()
    return abs(area) * 0.5


def recognize_shape(points: list[QPointF], fill_mode: str = "none") -> RecognizedShape | None:
    """Attempt to recognize a hand-drawn stroke as a clean geometric shape."""
    if len(points) < 5:
        return None

    xs = [p.x() for p in points]
    ys = [p.y() for p in points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    w = max_x - min_x
    h = max_y - min_y
    diag = math.hypot(w, h)
    if diag < 24.0:
        return None

    path_len = sum(_dist(points[i], points[i + 1]) for i in range(len(points) - 1))
    end_dist = _dist(points[0], points[-1])

    # 1. Arrow
    if end_dist > 25.0:
        furthest_idx = max(range(len(points)), key=lambda i: _dist(points[0], points[i]))
        tip = points[furthest_idx]
        shaft_len = _dist(points[0], tip)
        tail_len = sum(_dist(points[i], points[i + 1]) for i in range(furthest_idx, len(points) - 1))
        if (
            0.55 * len(points) <= furthest_idx <= 0.96 * len(points)
            and shaft_len > 30.0
            and 0.08 * shaft_len <= tail_len <= 0.45 * shaft_len
        ):
            max_shaft_dev = max(
                _dist_point_to_segment(points[i], points[0], tip)
                for i in range(furthest_idx + 1)
            )
            if max_shaft_dev <= max(12.0, 0.08 * shaft_len):
                return RecognizedShape(kind="arrow", points=[points[0], tip], fill_mode="none")

    # 2. Straight Line
    if end_dist > 24.0 and path_len <= end_dist * 1.18:
        max_dev = max(_dist_point_to_segment(p, points[0], points[-1]) for p in points)
        if max_dev <= max(10.0, 0.075 * end_dist):
            p0, p1 = points[0], points[-1]
            angle = abs(math.degrees(math.atan2(p1.y() - p0.y(), p1.x() - p0.x())))
            if angle < 4.0 or abs(angle - 180.0) < 4.0:
                avg_y = (p0.y() + p1.y()) * 0.5
                p0 = QPointF(p0.x(), avg_y)
                p1 = QPointF(p1.x(), avg_y)
            elif abs(angle - 90.0) < 4.0:
                avg_x = (p0.x() + p1.x()) * 0.5
                p0 = QPointF(avg_x, p0.y())
                p1 = QPointF(avg_x, p1.y())
            return RecognizedShape(kind="line", points=[p0, p1], fill_mode="none")

    # 3. Closed Shapes
    is_closed = end_dist <= max(42.0, 0.32 * diag) and path_len >= 60.0
    if not is_closed:
        return None

    rect = QRectF(min_x, min_y, max(w, 1.0), max(h, 1.0))
    resampled = _resample(points, 64)

    rx = max(w / 2.0, 1.0)
    ry = max(h / 2.0, 1.0)
    cx = min_x + rx
    cy = min_y + ry
    norm_radii = [math.hypot((p.x() - cx) / rx, (p.y() - cy) / ry) for p in resampled]
    mean_nr = sum(norm_radii) / len(norm_radii)
    std_nr = math.sqrt(sum((r - mean_nr) ** 2 for r in norm_radii) / len(norm_radii))
    mean_err = sum(abs(r - 1.0) for r in norm_radii) / len(norm_radii)

    if std_nr < 0.145 and mean_err < 0.135:
        aspect = rx / ry
        if 0.82 <= aspect <= 1.22:
            r_avg = (rx + ry) * 0.5
            circle_rect = QRectF(cx - r_avg, cy - r_avg, r_avg * 2.0, r_avg * 2.0)
            return RecognizedShape(kind="circle", rect=circle_rect, fill_mode=fill_mode)
        return RecognizedShape(kind="ellipse", rect=rect, fill_mode=fill_mode)

    closed_pts = list(points) + [points[0]]
    simp = _rdp(closed_pts, max(8.0, 0.065 * diag))
    if len(simp) >= 2 and _dist(simp[0], simp[-1]) < max(14.0, 0.08 * diag):
        simp = simp[:-1]

    if len(simp) == 3 and _polygon_area(simp) > 0.15 * w * h:
        return RecognizedShape(kind="triangle", points=simp, fill_mode=fill_mode)

    if len(simp) == 4 and _polygon_area(simp) > 0.35 * w * h:
        axis_aligned = True
        for i in range(4):
            a = simp[i]
            b = simp[(i + 1) % 4]
            ang = abs(math.degrees(math.atan2(b.y() - a.y(), b.x() - a.x()))) % 90.0
            if min(ang, 90.0 - ang) > 18.0:
                axis_aligned = False
                break
        if axis_aligned:
            return RecognizedShape(kind="rect", rect=rect, fill_mode=fill_mode)
        return RecognizedShape(kind="quad", points=simp, fill_mode=fill_mode)

    if len(simp) in (5, 6) and _polygon_area(simp) > 0.65 * w * h:
        return RecognizedShape(kind="rect", rect=rect, fill_mode=fill_mode)

    return None


def draw_recognized_shape(
    painter: QPainter,
    shape: RecognizedShape,
    tool: str,
    color: QColor,
    width: float,
    pulse_val: float = 1.0,
) -> None:
    """Render a RecognizedShape onto painter matching the active tool and fill mode."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    stroke_color = QColor(color)
    if tool == "highlighter":
        stroke_color.setAlpha(95)

    if shape.fill_mode == "solid" and shape.is_closed():
        fill_color = QColor(color)
        fill_color.setAlpha(255)
        painter.setBrush(QBrush(fill_color))
    elif shape.fill_mode == "translucent" and shape.is_closed():
        fill_color = QColor(color)
        fill_color.setAlpha(64)
        painter.setBrush(QBrush(fill_color))
    else:
        painter.setBrush(Qt.BrushStyle.NoBrush)

    if tool == "pulse_glow":
        outer_alpha = int((0.14 + 0.78 * pulse_val) * 255 * 0.45)
        mid_alpha = int((0.25 + 0.65 * pulse_val) * 255 * 0.65)
        outer_mult = 1.8 + 2.0 * pulse_val
        mid_mult = 1.3 + 0.8 * pulse_val
        for mult, alpha in ((outer_mult, outer_alpha), (mid_mult, mid_alpha)):
            glow_c = QColor(color)
            glow_c.setAlpha(max(10, min(255, alpha)))
            glow_pen = QPen(
                glow_c,
                width * mult,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(glow_pen)
            _paint_geometry(painter, shape, width * mult)
        core_c = QColor(color).lighter(145 + int(30 * pulse_val))
        core_c.setAlpha(int(210 + 40 * pulse_val))
        core_pen = QPen(
            core_c,
            max(1.5, width * 0.65),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(core_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        _paint_geometry(painter, shape, width)
    elif tool == "glow":
        for mult, alpha in ((2.6, 45), (1.8, 95)):
            glow_c = QColor(color)
            glow_c.setAlpha(alpha)
            glow_pen = QPen(
                glow_c,
                width * mult,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(glow_pen)
            _paint_geometry(painter, shape, width * mult)
        core_c = QColor(color).lighter(155)
        core_c.setAlpha(245)
        core_pen = QPen(
            core_c,
            max(1.5, width * 0.55),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(core_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        _paint_geometry(painter, shape, width)
    else:
        pen = QPen(
            stroke_color,
            width,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        _paint_geometry(painter, shape, width)

    painter.restore()


def _paint_callout_path(rect: QRectF) -> QPainterPath:
    """Build a speech callout rounded-rect path with a bottom-left pointer tail."""
    r = min(12.0, rect.width() * 0.2, rect.height() * 0.25)
    tail_h = max(10.0, min(22.0, rect.height() * 0.22))
    tail_x = rect.left() + min(26.0, rect.width() * 0.25)
    tail_w = max(10.0, min(18.0, rect.width() * 0.16))

    path = QPainterPath()
    path.moveTo(rect.left() + r, rect.top())
    path.lineTo(rect.right() - r, rect.top())
    path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + r)
    path.lineTo(rect.right(), rect.bottom() - r)
    path.quadTo(rect.right(), rect.bottom(), rect.right() - r, rect.bottom())
    path.lineTo(tail_x + tail_w, rect.bottom())
    path.lineTo(tail_x - 4.0, rect.bottom() + tail_h)
    path.lineTo(tail_x, rect.bottom())
    path.lineTo(rect.left() + r, rect.bottom())
    path.quadTo(rect.left(), rect.bottom(), rect.left(), rect.bottom() - r)
    path.lineTo(rect.left(), rect.top() + r)
    path.quadTo(rect.left(), rect.top(), rect.left() + r, rect.top())
    path.closeSubpath()
    return path


def _paint_geometry(painter: QPainter, shape: RecognizedShape, width: float) -> None:
    if shape.kind == "line" and len(shape.points) >= 2:
        painter.drawLine(shape.points[0], shape.points[1])
    elif shape.kind == "arrow" and len(shape.points) >= 2:
        p0, p1 = shape.points[0], shape.points[1]
        painter.drawLine(p0, p1)
        angle = math.atan2(p1.y() - p0.y(), p1.x() - p0.x())
        head_len = max(12.0, min(28.0, width * 3.2))
        spread = math.radians(28.0)
        b1 = QPointF(
            p1.x() - head_len * math.cos(angle - spread),
            p1.y() - head_len * math.sin(angle - spread),
        )
        b2 = QPointF(
            p1.x() - head_len * math.cos(angle + spread),
            p1.y() - head_len * math.sin(angle + spread),
        )
        painter.drawLine(p1, b1)
        painter.drawLine(p1, b2)
    elif shape.kind == "rect":
        painter.drawRect(shape.rect)
    elif shape.kind == "rounded_rect":
        rad = min(14.0, shape.rect.width() * 0.2, shape.rect.height() * 0.2)
        painter.drawRoundedRect(shape.rect, rad, rad)
    elif shape.kind in ("ellipse", "circle"):
        painter.drawEllipse(shape.rect)
    elif shape.kind == "callout":
        painter.drawPath(_paint_callout_path(shape.rect))
    elif shape.kind in ("triangle", "diamond", "quad") and len(shape.points) >= 3:
        painter.drawPolygon(QPolygonF(shape.points))
