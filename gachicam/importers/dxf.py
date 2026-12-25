from __future__ import annotations
import math
import re
from pathlib import Path

import ezdxf
from ezdxf.math import Vec2, bulge_center, bulge_radius

from gachicam.domain.model import (
    Job, Workpiece, ContourMill, VerticalDrill,
    OffsetSide, DrillMode, DrillPlungeMode,
)
from gachicam.geometry.primitives import Point, Line, Arc, Segment, EPS

WORKPIECE_RE = re.compile(r"^WORKPIECE_([A-Z0-9]+)_(\d+(?:\.\d+)?)$", re.I)
# AutoCAD layer names cannot use comma, so each pass is a repeated _Z token:
# F_R_D12_Z10_Z5_Z-0.3
MILL_RE = re.compile(
    r"^F_([LRC])_D(\d+(?:\.\d+)?)(?P<passes>(?:_Z[+-]?\d+(?:\.\d+)?)+)$",
    re.I,
)
VD_THROUGH_RE = re.compile(r"^VD_T(?:_(SF|SFS|FFF))?$", re.I)
VD_BLIND_RE = re.compile(r"^VD_B(\d+(?:\.\d+)?)(?:_(SF|SFS|FFF))?$", re.I)
Z_TOKEN_RE = re.compile(r"_Z([+-]?\d+(?:\.\d+)?)", re.I)


class SchemaError(ValueError):
    pass


def _lwpolyline_path(entity) -> tuple[list[Segment], bool]:
    raw = list(entity.get_points("xyb"))
    if len(raw) < 2:
        return [], bool(entity.is_closed)
    verts = [(Point(float(x), float(y)), float(b)) for x, y, b in raw]
    closed = bool(entity.is_closed)
    if closed and len(verts) > 2:
        a, b = verts[0][0], verts[-1][0]
        if abs(a.x-b.x) < EPS and abs(a.y-b.y) < EPS:
            verts.pop()
    n = len(verts)
    count = n if closed else n-1
    out: list[Segment] = []
    for i in range(count):
        p1, bulge = verts[i]
        p2 = verts[(i+1) % n][0]
        if math.hypot(p2.x-p1.x, p2.y-p1.y) <= EPS:
            continue
        if abs(bulge) <= EPS:
            out.append(Line(p1,p2))
        else:
            v1, v2 = Vec2(p1.x,p1.y), Vec2(p2.x,p2.y)
            c = bulge_center(v1,v2,bulge)
            r = float(bulge_radius(v1,v2,bulge))
            out.append(Arc(p1,p2,Point(float(c.x),float(c.y)),r,bulge>0,4.0*math.atan(bulge)))
    return out, closed


def _polyline_path(entity) -> tuple[list[Segment], bool]:
    if entity.dxftype() == "LWPOLYLINE":
        return _lwpolyline_path(entity)
    out: list[Segment] = []
    for ve in entity.virtual_entities():
        typ = ve.dxftype()
        if typ == "LINE":
            out.append(Line(Point(ve.dxf.start.x,ve.dxf.start.y), Point(ve.dxf.end.x,ve.dxf.end.y)))
        elif typ == "ARC":
            c = Point(ve.dxf.center.x,ve.dxf.center.y)
            r = float(ve.dxf.radius)
            a0 = math.radians(ve.dxf.start_angle)
            a1 = math.radians(ve.dxf.end_angle)
            p1 = Point(c.x+r*math.cos(a0),c.y+r*math.sin(a0))
            p2 = Point(c.x+r*math.cos(a1),c.y+r*math.sin(a1))
            sweep = (a1-a0) % (2*math.pi)
            out.append(Arc(p1,p2,c,r,True,sweep))
    return out, bool(entity.is_closed)


def _drill_plunge(value: str | None) -> DrillPlungeMode | None:
    return DrillPlungeMode(value.upper()) if value else None


def load_job(path: str | Path) -> Job:
    path = Path(path)
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    workpiece: Workpiece | None = None
    ops = []
    diagnostics: list[str] = []

    for e in msp:
        m = WORKPIECE_RE.match(e.dxf.layer)
        if not m:
            continue
        if e.dxftype() not in {"LWPOLYLINE", "POLYLINE"}:
            raise SchemaError(f"{e.dxf.layer}: Workpiece должен быть полилинией")
        geom, closed = _polyline_path(e)
        if not closed:
            raise SchemaError(f"{e.dxf.layer}: Workpiece должен быть замкнут")
        if workpiece is not None:
            raise SchemaError("В прототипе допускается ровно один Workpiece")
        workpiece = Workpiece(m.group(1).upper(), float(m.group(2)), tuple(geom), True)

    if workpiece is None:
        raise SchemaError("Не найден слой Workpiece_<MATERIAL>_<THICKNESS>, например Workpiece_DSP_16")

    for e in msp:
        layer = e.dxf.layer.strip()
        if WORKPIECE_RE.match(layer):
            continue

        mm = MILL_RE.match(layer)
        if mm:
            if e.dxftype() not in {"LWPOLYLINE", "POLYLINE"}:
                diagnostics.append(f"{layer}: пропущен {e.dxftype()}, фрезеровка ждёт полилинию")
                continue
            geom, closed = _polyline_path(e)
            if not geom:
                diagnostics.append(f"{layer}: пустая траектория")
                continue
            passes = tuple(float(v) for v in Z_TOKEN_RE.findall(mm.group("passes")))
            if not passes:
                raise SchemaError(f"{layer}: не найдено ни одного Z-прохода")
            ops.append(ContourMill(layer, tuple(geom), closed, OffsetSide(mm.group(1).upper()), float(mm.group(2)), passes))
            continue

        mt = VD_THROUGH_RE.match(layer)
        mb = VD_BLIND_RE.match(layer)
        if mt or mb:
            if e.dxftype() != "CIRCLE":
                diagnostics.append(f"{layer}: сверление ждёт CIRCLE, получен {e.dxftype()}")
                continue
            if mt:
                mode, depth, plunge = DrillMode.THROUGH, None, _drill_plunge(mt.group(1))
            else:
                depth = float(mb.group(1))
                if depth <= 0:
                    raise SchemaError(f"{layer}: глубина глухого сверления должна быть > 0")
                if depth >= workpiece.thickness:
                    raise SchemaError(
                        f"{layer}: глубина {depth:g} мм не является глухой для материала {workpiece.thickness:g} мм; "
                        "для сквозного отверстия используйте VD_T"
                    )
                mode, plunge = DrillMode.BLIND, _drill_plunge(mb.group(2))
            ops.append(VerticalDrill(
                layer, float(e.dxf.center.x), float(e.dxf.center.y),
                float(e.dxf.radius)*2.0, mode, depth, plunge,
            ))
            continue

        if layer not in {"0", "DEFPOINTS"}:
            diagnostics.append(f"Неизвестный слой '{layer}' ({e.dxftype()}) — проигнорирован")

    return Job(path, workpiece, tuple(ops), tuple(diagnostics))
