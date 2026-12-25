"""W3/W4/W6 experimental OSAI/Beaver dialect posts.

Evidence: real machine .cnc programs, see docs/W346_EVIDENCE_AND_LIMITS.md.
Only CONTOUR milling and VERTICAL drill are implemented.  No horizontal drills,
profile cutters, saws, or controller-origin probing.  Missing tool = hard error.
Machine postprocessors are not machine-certified: dry-run mandatory.
"""
from __future__ import annotations
from pathlib import Path
import math

from gachicam.domain.model import Job, ContourMill, VerticalDrill, DrillMode, OffsetSide
from gachicam.geometry.primitives import Arc, Line, Point
from gachicam.geometry.offset import build_offset_path, arc_signed_sweep
from gachicam.geometry.transforms import transform_from_profile, geometry_bounds
from gachicam.planning.profiles import MachineProfile, resolve_mill_tool
from .common import fmt


def _op_line(segment, z: float, feed_word: str) -> str:
    if isinstance(segment, Line):
        return f"G1 X{fmt(segment.end.x)} Y{fmt(segment.end.y)} Z{fmt(z)}{feed_word}"
    signed_sweep = arc_signed_sweep(segment)
    if abs(signed_sweep) < 1e-9 or abs(signed_sweep) >= 2 * math.pi - 1e-7:
        raise ValueError('OSAI: дуга почти 0°/360° требует разбиения')
    radius = -segment.radius if abs(signed_sweep) > math.pi + 1e-8 else segment.radius
    return (f"{'G3' if segment.ccw else 'G2'} X{fmt(segment.end.x)} Y{fmt(segment.end.y)} "
            f"Z{fmt(z)} R{fmt(radius)}{feed_word}")


def _drill_parameters(job, profile, drill):
    d=round(drill.diameter,2)
    catalog=profile.data.get('drill_tools',{})
    tool=catalog.get(d) or catalog.get(str(d)) or catalog.get(f'{d:.1f}')
    if tool is None:
        raise ValueError(f'{profile.id}: Ø{d:g} отсутствует в библиотеке сверл. ' 
                         'Укажи подтвержденный T и режимы в редакторе инструментов.')
    # Canonical Z=bottom, blind-depth measured from TOP; for these machines Z0=TOP.
    extra=float(profile.data.get('through_drill_extra',1.0))
    bottom_zero=profile.data.get('coordinates',{}).get('z_zero')=='material_bottom'
    target=(-extra if bottom_zero else -(job.workpiece.thickness+extra)) if drill.mode is DrillMode.THROUGH else (job.workpiece.thickness-float(drill.depth) if bottom_zero else -float(drill.depth))
    if drill.mode is DrillMode.BLIND and (drill.depth is None or drill.depth > job.workpiece.thickness):
        raise ValueError(f'{profile.id}: недопустима глубина глухого сверления {drill.depth}')
    return (int(tool['slot']),int(tool['speed']),int(tool['feed']),target,
            drill.mode.value, drill.plunge_mode.value if drill.plunge_mode else 'AUTO')


def _start(profile, job, machine_width, machine_height):
    if profile.id=='W4':
        return ['G90','G40','G80','M52','M143','(UAO,1)','G79 Z0','(UAO,1)','M54']
    # W3/W6 ExciCAM/OSAI envelope observed in real files.
    return [
        f';Material Size = {fmt(machine_width)},{fmt(machine_height)},{fmt(job.workpiece.thickness)}',
        f'#E11={fmt(machine_width)}',f'#E12={fmt(machine_height)}',f'#E13={fmt(job.workpiece.thickness)}',
        '(GTO,EXIT,E49=1)','(GTO,EXCT,E49=2)',
        '(DIS,"E49 IS ERROR=",E49)','M02','"EXCT"',
        'G90','G40','G80','T0','G79 Z0',
    ]


def _finish(profile):
    if profile.id=='W4':
        return ['M05','M52','T0','G79 Z0','G79 X1000 Y2700','M142','M30']
    # Distinct observed park targets; configurable for each machine.
    park=profile.data.get('park_xy',[0,-1900] if profile.id=='W3' else [2450,700])
    return ['M05','M52','M5','T0','G79 Z0',
            f'G79 X{fmt(float(park[0]))} Y{fmt(float(park[1]))}','M15','"EXIT"',';']


def _emit_drills(result, job, profile, transform, drill_run):
    slot,speed,feed,_,mode,plunge=_drill_parameters(job,profile,drill_run[0])
    # The first hole is always explicit, and the cycle is modal for subsequent holes.
    if profile.id=='W4':
        result.extend(['(UAO,1)','M54'])
    result.extend(['M52',f'M63 T{slot}',f'M13 S{speed}','G17','G80','G0 Z50'])
    active_z=None
    for drill in drill_run:
        s,sp,f,z,m,pl=_drill_parameters(job,profile,drill)
        if (s,sp,f,m,pl)!=(slot,speed,feed,mode,plunge):
            raise ValueError(f'{profile.id}: внутреннее нарушение группировки сверления')
        p=transform.point(Point(drill.x,drill.y))
        if active_z is None or abs(active_z-z)>1e-7:
            if active_z is not None:
                result.extend(['G80','G0 Z50'])
            # W4 examples use G0 XY, G81 Z...; W3/W6 examples G81 Z..., XY.
            if profile.id=='W4':
                result.extend([f'G0 X{fmt(p.x)} Y{fmt(p.y)}',
                               f'G81 Z{fmt(z)} R20 F{feed}',f'X{fmt(p.x)} Y{fmt(p.y)}'])
            else:
                result.extend([f'G81 Z{fmt(z)} R20 F{feed}',f'X{fmt(p.x)} Y{fmt(p.y)}'])
            active_z=z
        else:
            result.append(f'X{fmt(p.x)} Y{fmt(p.y)}')
    result.extend(['G80','G0 Z50','T0'])


def _emit_mill(result, job, profile, transform, op):
    tool=resolve_mill_tool(profile,job.workpiece.material,op.diameter)
    off=op.diameter/2 * (1 if op.side is OffsetSide.LEFT else (-1 if op.side is OffsetSide.RIGHT else 0))
    canonical_path=build_offset_path(list(op.geometry),off,op.closed)
    if not canonical_path:
        raise ValueError(f'{profile.id}: пустая эквидистанта {op.layer}')
    transformed=transform.segments(canonical_path)
    start=transformed[0].start
    # No G41/G42 on these machines based on existing programs: tool-center math already done.
    result.extend(['G80','G0 Z50',f'M06 T{int(tool["slot"])}',f'M03 S{int(tool["speed"])}'])
    if profile.id=='W4':
        result.extend(['(DLY,3)','M49','G27','G17'])
    else:
        result.extend(['M54','M49','G27','G17'])
    for canonical_z in op.passes_z:
        bottom_zero=profile.data.get('coordinates',{}).get('z_zero')=='material_bottom'
        machine_z=canonical_z if bottom_zero else canonical_z-job.workpiece.thickness
        result.extend(['G0 Z50',f'G0 X{fmt(start.x)} Y{fmt(start.y)}',
                       'G0 Z30',f'G1 Z{fmt(machine_z)} F{int(tool["plunge"])}'])
        for i,s in enumerate(transformed):
            result.append(_op_line(s,machine_z, f' F{int(tool["feed"])}' if i==0 else ''))
        result.append('G0 Z50')
    result.extend(['G80','M05','M52','T0'])


def write_beaver(job: Job, profile: MachineProfile, output: str|Path) -> Path:
    if profile.id not in {'W3','W4','W6'}:
        raise ValueError('Beaver dialect expects W3/W4/W6')
    xy=transform_from_profile(profile.data,job.workpiece.geometry)
    xmin,ymin,xmax,ymax=geometry_bounds(xy.segments(job.workpiece.geometry))
    raw=_start(profile,job,xmax-xmin,ymax-ymin)
    index=0
    while index<len(job.operations):
        op=job.operations[index]
        if isinstance(op,VerticalDrill):
            key=_drill_parameters(job,profile,op)
            compatibility=key[:3]+key[4:]
            group=[op];cursor=index+1
            while cursor<len(job.operations) and isinstance(job.operations[cursor],VerticalDrill):
                test=_drill_parameters(job,profile,job.operations[cursor])
                if test[:3]+test[4:]!=compatibility:break
                group.append(job.operations[cursor]);cursor+=1
            _emit_drills(raw,job,profile,xy,group)
            index=cursor
        elif isinstance(op,ContourMill):
            # Real W3/W4/W6 programs explicitly reset the drilling spindle
            # before switching from M63/G81 to M06 contour milling.
            if index>0 and isinstance(job.operations[index-1],VerticalDrill):
                raw.extend(['M05','M48','M52','M15','T0','G80','T0','M05','M52','G79 Z0'])
            _emit_mill(raw,job,profile,xy,op)
            index+=1
        else:
            raise ValueError(f'{profile.id}: неподдерживаемая операция {type(op).__name__}')
    raw.extend(_finish(profile))
    start_line=10 if profile.id=='W4' else 100
    lines=[]
    for s in raw:
        # W4 (UAO,1)/(DLY,3) statements are numbered in every reference.
        # W3/W6 Exci envelope directives are outside N numbering.
        if profile.id != 'W4' and (s.startswith((';','#','(', '"')) or s=='M02'):
            lines.append(s)
        elif profile.id=='W4' or s.startswith(('G','M','T','X')):
            lines.append(f'N{start_line} {s}')
            start_line+=10
        else:
            raise ValueError(f'{profile.id}: неожиданная строка постпроцессора {s!r}')
    result=Path(output)
    result.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return result


def write_w3(job: Job, profile: MachineProfile, output: str|Path):return write_beaver(job,profile,output)
def write_w4(job: Job, profile: MachineProfile, output: str|Path):return write_beaver(job,profile,output)
def write_w6(job: Job, profile: MachineProfile, output: str|Path):return write_beaver(job,profile,output)
