from __future__ import annotations
from dataclasses import replace
import math

from .primitives import Point, Line, Arc, CollapsedArc, Segment, OffsetPrimitive, EPS, JOIN_EPS, dist2, unit

GEOMETRY_CORE_VERSION = "1.1.0-collapsed-arc"


def _cross(a: Point, b: Point) -> float:
    return a.x * b.y - a.y * b.x


def _offset_one(seg: Segment, offset: float) -> OffsetPrimitive:
    if isinstance(seg, Line):
        d = seg.end - seg.start
        m = d.magnitude
        if m <= EPS:
            raise ValueError("Нулевой линейный сегмент")
        n = Point(-d.y / m, d.x / m) * offset
        return Line(seg.start + n, seg.end + n)

    direction_sign = 1.0 if seg.ccw else -1.0
    r = seg.radius - offset * direction_sign
    # Fundamental boundary case: Roff == 0 is a point, not an error.
    if r < -JOIN_EPS:
        raise ValueError(
            f"Эквидистанта инвертирует дугу: исходный R={seg.radius:.6f}, "
            f"offset={offset:.6f}, новый R={r:.6f}"
        )
    if abs(r) <= JOIN_EPS:
        return CollapsedArc(seg.center)

    scale = r / seg.radius
    q0 = seg.center + (seg.start - seg.center) * scale
    q1 = seg.center + (seg.end - seg.center) * scale
    return Arc(q0, q1, seg.center, r, seg.ccw, seg.source_sweep)


def _line_line(a: Line, b: Line) -> list[Point]:
    p, r = a.start, a.end - a.start
    q, s = b.start, b.end - b.start
    den = _cross(r, s)
    if abs(den) <= EPS:
        return []
    t = _cross(q - p, s) / den
    return [p + r * t]


def _line_circle(line: Line, arc: Arc) -> list[Point]:
    p, d, c, r = line.start, line.end - line.start, arc.center, arc.radius
    aa = d.dot(d)
    if aa <= EPS:
        return []
    f = p - c
    bb = 2.0 * f.dot(d)
    cc = f.dot(f) - r * r
    disc = bb * bb - 4.0 * aa * cc
    if disc < -JOIN_EPS:
        return []
    disc = max(0.0, disc)
    root = math.sqrt(disc)
    t1 = (-bb - root) / (2.0 * aa)
    t2 = (-bb + root) / (2.0 * aa)
    out = [p + d * t1]
    if abs(t2 - t1) > JOIN_EPS:
        out.append(p + d * t2)
    return out


def _circle_circle(a: Arc, b: Arc) -> list[Point]:
    c0, c1, r0, r1 = a.center, b.center, a.radius, b.radius
    delta = c1 - c0
    d = delta.magnitude
    if d <= EPS or d > r0 + r1 + JOIN_EPS or d < abs(r0-r1) - JOIN_EPS:
        return []
    x = (r0*r0 - r1*r1 + d*d) / (2*d)
    h2 = r0*r0 - x*x
    if h2 < -JOIN_EPS:
        return []
    h = math.sqrt(max(0.0, h2))
    u = delta / d
    mid = c0 + u*x
    perp = Point(-u.y, u.x)
    p1 = mid + perp*h
    return [p1] if h <= JOIN_EPS else [p1, mid - perp*h]


def _intersections(a: Segment, b: Segment) -> list[Point]:
    if isinstance(a, Line) and isinstance(b, Line):
        return _line_line(a, b)
    if isinstance(a, Line) and isinstance(b, Arc):
        return _line_circle(a, b)
    if isinstance(a, Arc) and isinstance(b, Line):
        return _line_circle(b, a)
    return _circle_circle(a, b)  # type: ignore[arg-type]


def _best_join(a: Segment, b: Segment) -> Point | None:
    pts = _intersections(a, b)
    if not pts:
        return None
    return min(pts, key=lambda p: dist2(p, a.end) + dist2(p, b.start))


def _source_tangent(seg: Segment, at_end: bool) -> Point:
    if isinstance(seg, Line):
        return unit(seg.end - seg.start)
    p = seg.end if at_end else seg.start
    radial = unit(p - seg.center)
    return Point(-radial.y, radial.x) if seg.ccw else Point(radial.y, -radial.x)


def _circle_tangent(center: Point, point: Point, ccw: bool) -> Point:
    radial = unit(point - center)
    return Point(-radial.y, radial.x) if ccw else Point(radial.y, -radial.x)


def _round_join(source_a: Segment, source_b: Segment, a: Segment, b: Segment, offset: float) -> Arc | None:
    if abs(offset) <= JOIN_EPS:
        return None
    center = source_a.end
    if dist2(center, source_b.start) > 1e-8:
        raise ValueError("Соседние исходные сегменты не имеют общей вершины")
    start, end, radius = a.end, b.start, abs(offset)
    tol = max(1e-6, radius * 1e-7)
    if abs((start-center).magnitude-radius) > tol or abs((end-center).magnitude-radius) > tol:
        return None
    ta = _source_tangent(source_a, True)
    tb = _source_tangent(source_b, False)
    score_ccw = _circle_tangent(center, start, True).dot(ta) + _circle_tangent(center, end, True).dot(tb)
    score_cw = _circle_tangent(center, start, False).dot(ta) + _circle_tangent(center, end, False).dot(tb)
    return Arc(start, end, center, radius, score_ccw >= score_cw, None, round_join=True)


def _with_start(seg: Segment, p: Point) -> Segment:
    return replace(seg, start=p)


def _with_end(seg: Segment, p: Point) -> Segment:
    return replace(seg, end=p)


def build_offset_path(source: list[Segment], offset: float, closed: bool) -> list[Segment]:
    """Exact offset with round joins and support for an arc collapsing to a point."""
    if not source:
        return []
    raw: list[OffsetPrimitive] = [_offset_one(s, offset) for s in source]
    connectors: dict[int, Arc] = {}
    pair_count = len(raw) if closed else len(raw)-1

    for i in range(pair_count):
        j = (i+1) % len(raw)
        a, b = raw[i], raw[j]

        # R_arc == R_offset: the offset arc is exactly its center point.
        # It becomes a topological vertex and is omitted from executable geometry.
        if isinstance(a, CollapsedArc) and isinstance(b, CollapsedArc):
            continue
        if isinstance(a, CollapsedArc):
            raw[j] = _with_start(b, a.point)  # type: ignore[arg-type]
            continue
        if isinstance(b, CollapsedArc):
            raw[i] = _with_end(a, b.point)
            continue

        if dist2(a.end, b.start) <= JOIN_EPS*JOIN_EPS:
            m = Point((a.end.x+b.start.x)/2, (a.end.y+b.start.y)/2)
            raw[i], raw[j] = _with_end(a,m), _with_start(b,m)
            continue
        join = _best_join(a,b)
        if join is not None:
            raw[i], raw[j] = _with_end(a,join), _with_start(b,join)
        else:
            rj = _round_join(source[i], source[j], a, b, offset)
            if rj:
                connectors[i] = rj
            elif abs(offset) <= JOIN_EPS:
                m = Point((a.end.x+b.start.x)/2, (a.end.y+b.start.y)/2)
                raw[i], raw[j] = _with_end(a,m), _with_start(b,m)
            else:
                raise ValueError("Не удалось корректно сопрячь соседние эквидистанты")

    out: list[Segment] = []
    for i, item in enumerate(raw):
        if not isinstance(item, CollapsedArc):
            # omit zero-length lines possibly created by multiple collapses
            if isinstance(item, Line) and dist2(item.start,item.end) <= JOIN_EPS*JOIN_EPS:
                pass
            else:
                out.append(item)
        conn = connectors.get(i)
        if conn and dist2(conn.start,conn.end) > JOIN_EPS*JOIN_EPS:
            out.append(conn)
    return out


def arc_signed_sweep(seg: Arc) -> float:
    c = seg.center
    a0 = math.atan2(seg.start.y-c.y, seg.start.x-c.x)
    a1 = math.atan2(seg.end.y-c.y, seg.end.x-c.x)
    if seg.ccw:
        sw = (a1-a0) % (2*math.pi)
        if sw <= EPS and dist2(seg.start,seg.end) <= JOIN_EPS*JOIN_EPS:
            sw = abs(seg.source_sweep or 0.0)
        return sw
    sw = (a0-a1) % (2*math.pi)
    if sw <= EPS and dist2(seg.start,seg.end) <= JOIN_EPS*JOIN_EPS:
        sw = abs(seg.source_sweep or 0.0)
    return -sw
