from __future__ import annotations
from dataclasses import dataclass
import math

EPS = 1e-9
JOIN_EPS = 1e-7


@dataclass(frozen=True)
class Point:
    x: float
    y: float

    def __add__(self, other: "Point") -> "Point":
        return Point(self.x + other.x, self.y + other.y)

    def __sub__(self, other: "Point") -> "Point":
        return Point(self.x - other.x, self.y - other.y)

    def __mul__(self, scalar: float) -> "Point":
        return Point(self.x * scalar, self.y * scalar)

    __rmul__ = __mul__

    def __truediv__(self, scalar: float) -> "Point":
        return Point(self.x / scalar, self.y / scalar)

    def dot(self, other: "Point") -> float:
        return self.x * other.x + self.y * other.y

    @property
    def magnitude(self) -> float:
        return math.hypot(self.x, self.y)


@dataclass(frozen=True)
class Line:
    start: Point
    end: Point
    kind: str = "line"
    round_join: bool = False


@dataclass(frozen=True)
class Arc:
    start: Point
    end: Point
    center: Point
    radius: float
    ccw: bool
    source_sweep: float | None = None
    kind: str = "arc"
    round_join: bool = False


@dataclass(frozen=True)
class CollapsedArc:
    """Offset of an arc whose resulting radius is exactly zero."""
    point: Point
    kind: str = "collapsed_arc"


Segment = Line | Arc
OffsetPrimitive = Line | Arc | CollapsedArc


def dist2(a: Point, b: Point) -> float:
    dx = a.x - b.x
    dy = a.y - b.y
    return dx * dx + dy * dy


def unit(v: Point) -> Point:
    m = v.magnitude
    if m <= EPS:
        raise ValueError("Нулевой вектор не имеет направления")
    return v / m
