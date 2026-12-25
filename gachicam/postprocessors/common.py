from __future__ import annotations
import math
from gachicam.geometry.primitives import Point, Line, Arc, Segment
from gachicam.geometry.offset import arc_signed_sweep


def fmt(v: float, digits: int = 3) -> str:
    s = f"{v:.{digits}f}".rstrip("0").rstrip(".")
    return "0" if s in {"-0", ""} else s


def tangent_angle(seg: Segment, at_start: bool) -> float:
    if isinstance(seg, Line):
        return math.atan2(seg.end.y-seg.start.y, seg.end.x-seg.start.x) % (2*math.pi)
    p = seg.start if at_start else seg.end
    r = math.atan2(p.y-seg.center.y,p.x-seg.center.x)
    return (r + (math.pi/2 if seg.ccw else -math.pi/2)) % (2*math.pi)


def workpiece_bounds(segments: tuple[Segment,...]) -> tuple[float,float,float,float]:
    xs=[]; ys=[]
    for s in segments:
        xs += [s.start.x,s.end.x]; ys += [s.start.y,s.end.y]
        if isinstance(s,Arc):
            a0=math.atan2(s.start.y-s.center.y,s.start.x-s.center.x)
            sw=arc_signed_sweep(s)
            mag=abs(sw)
            for a in (0,math.pi/2,math.pi,3*math.pi/2):
                rel=(a-a0)%(2*math.pi) if s.ccw else (a0-a)%(2*math.pi)
                if rel <= mag+1e-9:
                    xs.append(s.center.x+s.radius*math.cos(a)); ys.append(s.center.y+s.radius*math.sin(a))
    return min(xs),min(ys),max(xs),max(ys)
