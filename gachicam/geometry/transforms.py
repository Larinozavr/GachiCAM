from __future__ import annotations
from dataclasses import dataclass
import math

from .primitives import Point, Line, Arc, Segment, EPS


@dataclass(frozen=True)
class XYTransform:
    """2D affine machine-coordinate transform.

    Matrix part:
        Xm = a*X + b*Y + tx
        Ym = c*X + d*Y + ty

    det > 0 preserves handedness (G02/G03 stay as-is).
    det < 0 mirrors handedness (G02/G03 must swap).
    """
    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    d: float = 1.0
    tx: float = 0.0
    ty: float = 0.0

    @property
    def determinant(self) -> float:
        return self.a * self.d - self.b * self.c

    def point(self, p: Point) -> Point:
        return Point(
            self.a * p.x + self.b * p.y + self.tx,
            self.c * p.x + self.d * p.y + self.ty,
        )

    def segment(self, seg: Segment) -> Segment:
        if isinstance(seg, Line):
            return Line(self.point(seg.start), self.point(seg.end), round_join=seg.round_join)
        mirrored = self.determinant < 0
        return Arc(
            self.point(seg.start),
            self.point(seg.end),
            self.point(seg.center),
            seg.radius,
            (not seg.ccw) if mirrored else seg.ccw,
            (-seg.source_sweep if (seg.source_sweep is not None and mirrored) else seg.source_sweep),
            round_join=seg.round_join,
        )

    def segments(self, segments) -> list[Segment]:
        return [self.segment(s) for s in segments]


IDENTITY = XYTransform()
# Supported for future machines, but NOT used by W5/W3/W4: this is a reflection.
SWAP_XY = XYTransform(a=0.0, b=1.0, c=1.0, d=0.0)
MIRROR_X = XYTransform(a=-1.0, b=0.0, c=0.0, d=1.0)
MIRROR_Y = XYTransform(a=1.0, b=0.0, c=0.0, d=-1.0)


def _norm_angle(a: float) -> float:
    return a % (2.0 * math.pi)


def _arc_contains_angle(seg: Arc, angle: float) -> bool:
    """True if cardinal angle belongs to the finite source arc."""
    a0 = _norm_angle(math.atan2(seg.start.y - seg.center.y, seg.start.x - seg.center.x))
    at = _norm_angle(angle)
    if seg.ccw:
        sweep = (_norm_angle(math.atan2(seg.end.y-seg.center.y, seg.end.x-seg.center.x)) - a0) % (2.0*math.pi)
        rel = (at - a0) % (2.0*math.pi)
    else:
        sweep = (a0 - _norm_angle(math.atan2(seg.end.y-seg.center.y, seg.end.x-seg.center.x))) % (2.0*math.pi)
        rel = (a0 - at) % (2.0*math.pi)
    # A closed/full arc is not expected as one LWPOLYLINE bulge segment, but source_sweep
    # lets us handle a near-full segment safely.
    if seg.source_sweep is not None and abs(seg.source_sweep) > sweep + 1e-7:
        sweep = abs(seg.source_sweep)
    return rel <= sweep + 1e-9


def geometry_bounds(segments) -> tuple[float, float, float, float]:
    """Exact XY bounds for LINE/ARC geometry."""
    pts: list[Point] = []
    for seg in segments:
        pts.extend((seg.start, seg.end))
        if isinstance(seg, Arc):
            for a in (0.0, math.pi/2.0, math.pi, 3.0*math.pi/2.0):
                if _arc_contains_angle(seg, a):
                    pts.append(Point(seg.center.x + seg.radius*math.cos(a),
                                     seg.center.y + seg.radius*math.sin(a)))
    if not pts:
        raise ValueError("Нельзя построить machine transform: геометрия Workpiece пуста")
    return (
        min(p.x for p in pts), min(p.y for p in pts),
        max(p.x for p in pts), max(p.y for p in pts),
    )


def _rotate_90_ccw_fit(workpiece_geometry) -> XYTransform:
    """Rotate canonical workpiece +90° CCW and translate it into positive machine XY.

    For a canonical rectangle [xmin..xmax] x [ymin..ymax]:
        Xm = ymax - Y
        Ym = X - xmin

    Resulting machine extents are HEIGHT x WIDTH. det=+1, so arc handedness is preserved.
    """
    xmin, ymin, xmax, ymax = geometry_bounds(workpiece_geometry)
    return XYTransform(a=0.0, b=-1.0, c=1.0, d=0.0, tx=ymax, ty=-xmin)


def _rotate_90_cw_fit(workpiece_geometry) -> XYTransform:
    """Rotate canonical workpiece -90° CW and translate into positive machine XY."""
    xmin, ymin, xmax, ymax = geometry_bounds(workpiece_geometry)
    return XYTransform(a=0.0, b=1.0, c=-1.0, d=0.0, tx=-ymin, ty=xmax)


def transform_from_profile(data: dict, workpiece_geometry=None) -> XYTransform:
    """Build transform from machine-profile configuration.

    Named modes:
      identity          : no change
      rotate_90_ccw_fit : +90° rotation, translated to positive XY (requires Workpiece)
      rotate_90_cw_fit  : -90° rotation, translated to positive XY (requires Workpiece)
      swap_xy           : reflection X<->Y (future/diagnostic use)
      mirror_x/y        : reflections (future/diagnostic use)

    An explicit matrix with a,b,c,d,tx,ty is also supported.
    """
    coords = data.get("coordinates", {}) or {}
    xy = coords.get("xy", "identity")
    if isinstance(xy, str):
        mode = xy.lower().strip()
        if mode == "identity":
            return IDENTITY
        if mode == "rotate_90_ccw_fit":
            if workpiece_geometry is None:
                raise ValueError("rotate_90_ccw_fit требует геометрию Workpiece")
            return _rotate_90_ccw_fit(workpiece_geometry)
        if mode == "rotate_90_cw_fit":
            if workpiece_geometry is None:
                raise ValueError("rotate_90_cw_fit требует геометрию Workpiece")
            return _rotate_90_cw_fit(workpiece_geometry)
        if mode == "swap_xy":
            return SWAP_XY
        if mode == "mirror_x":
            return MIRROR_X
        if mode == "mirror_y":
            return MIRROR_Y
        raise ValueError(f"Неизвестное XY-преобразование: {xy}")
    return XYTransform(
        a=float(xy.get("a", 1.0)), b=float(xy.get("b", 0.0)),
        c=float(xy.get("c", 0.0)), d=float(xy.get("d", 1.0)),
        tx=float(xy.get("tx", 0.0)), ty=float(xy.get("ty", 0.0)),
    )
