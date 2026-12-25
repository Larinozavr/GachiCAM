"""Conservative bridge: existing ordered GachiCAM Job -> KDT XML drilling.

The job adapter only knows vertical holes. Horizontal drilling and reverse-face
DXF markers are handled by gachicam_kdt.dxf.from_dxf, not silently dropped.
"""
from __future__ import annotations

from gachicam.domain.model import ContourMill, VerticalDrill, DrillMode
from gachicam.geometry.primitives import Arc, Line
from .cam_adapter import from_cam_operations
from .model import Panel


def _bounds_from_workpiece(geometry):
    if len(geometry) != 4 or any(not isinstance(s, Line) for s in geometry):
        raise ValueError('KDT: требуется прямоугольный Workpiece из четырёх прямых сегментов')
    points = [(float(s.start.x),float(s.start.y)) for s in geometry]
    for a,b in zip(geometry, list(geometry[1:])+[geometry[0]]):
        if abs(a.end.x-b.start.x)>1e-5 or abs(a.end.y-b.start.y)>1e-5:
            raise ValueError('KDT: Workpiece не замкнут последовательно')
    xs=[p[0] for p in points];ys=[p[1] for p in points]
    xmin,xmax=min(xs),max(xs);ymin,ymax=min(ys),max(ys)
    if xmin==xmax or ymin==ymax:
        raise ValueError('KDT: нулевой габарит заготовки')
    expected={(xmin,ymin),(xmin,ymax),(xmax,ymin),(xmax,ymax)}
    if set(points) != expected or any(not (abs(s.start.x-s.end.x)<1e-5 or abs(s.start.y-s.end.y)<1e-5) for s in geometry):
        raise ValueError('KDT: Workpiece должен быть прямоугольником, параллельным XY')
    return xmin,ymin,xmax,ymax


def from_gachicam_job(job, *, through_extra=None, face='TOP', coordinate_system=3):
    """Return KDT Program respecting the operator's CURRENT operation order.

    No implicit bottom mirroring. face TOP/BACK applies to current Job's VD
    operations. Reject milling, missing options and unknown source DXF layers.
    
    through_extra must be explicitly supplied if the queue contains VD_T.
    Positive depth is always measured from the chosen panel surface.
    """
    face=face.upper()
    if face not in ('TOP','BACK'):
        raise ValueError('KDT: для экспорта очереди выбери TOP либо BACK')
    if job.diagnostics:
        raise ValueError('KDT: исходный DXF содержит пропущенные/неизвестные объекты: '+ '; '.join(job.diagnostics[:3]) + '. Используй отдельный экспорт DXF → KDT XML для GC_HDRILL/VD_BACK.')
    xmin,ymin,xmax,ymax=_bounds_from_workpiece(job.workpiece.geometry)
    panel=Panel(xmax-xmin,ymax-ymin,float(job.workpiece.thickness),
                name=job.source.stem,material=job.workpiece.material,
                coordinate_system=coordinate_system)
    operations=[]
    for i,op in enumerate(job.operations,1):
        if isinstance(op,ContourMill):
            raise ValueError(f'KDT: операция #{i} — фрезеровка; нельзя молча исключить её из XML')
        if not isinstance(op,VerticalDrill):
            raise ValueError(f'KDT: операция #{i} неподдерживаемого типа {type(op).__name__}')
        data={'kind':'vertical','face':face.lower(),
              'x':op.x-xmin,'y':op.y-ymin,'diameter':op.diameter,
              'through':op.mode is DrillMode.THROUGH}
        if op.mode is DrillMode.BLIND:
            data['depth']=op.depth
        operations.append(data)
    if through_extra is not None and not (0<=float(through_extra)<=20):
        raise ValueError('KDT: допуск выхода сверла должен быть в диапазоне 0..20 мм')
    return from_cam_operations(panel,operations,through_extra=through_extra)
