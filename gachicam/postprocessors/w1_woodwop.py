from __future__ import annotations
from pathlib import Path
import math

from gachicam.domain.model import Job, ContourMill, VerticalDrill, DrillMode, DrillPlungeMode, OffsetSide
from gachicam.geometry.primitives import Line, Arc
from gachicam.geometry.offset import arc_signed_sweep
from gachicam.planning.profiles import MachineProfile, resolve_mill_tool
from .common import workpiece_bounds, tangent_angle


def _num(v: float) -> str:
    if abs(v-round(v))<1e-9: return str(int(round(v)))
    return f"{v:.3f}".rstrip("0").rstrip(".")


def _header(bsx,bsy,bsz):
    return ["[H",'VERSION="4.0 Alpha"','HP="1"','IN="0"','GX="0"','BFS="1"','GY="0"','GXY="0"','UP="0"','FM="1"','FW="800"','ZS="20"','HS="0"','OP="1"','MAT="WEEKE"','DN="STANDARD"','INCH="0"','VIEW="NOMIRROR"','ANZ="1"','BES="0"','ENT="0"',f'_BSX={bsx:.6f}',f'_BSY={bsy:.6f}',f'_BSZ={bsz:.6f}','_FNX=0.000000','_FNY=0.000000','_RNX=0.000000','_RNY=0.000000','_RNZ=0.000000',f'_RX={bsx:.6f}',f'_RY={bsy:.6f}',""]


def _contour(lines:list[str], cid:int, geom) -> int:
    lines += [f"]{cid}","$E0","KP ",f"X={_num(geom[0].start.x)}",f"Y={_num(geom[0].start.y)}","Z=0","KO=00",f".X={geom[0].start.x:.6f}",f".Y={geom[0].start.y:.6f}",".Z=0.000000",".KO=0",""]
    idx=0
    for s in geom:
        idx+=1
        lines += [f"$E{idx}"]
        if isinstance(s,Line):
            wi=tangent_angle(s,True)
            lines += ["KL ",f"X={_num(s.end.x)}",f"Y={_num(s.end.y)}","Z=0",f".X={s.end.x:.6f}",f".Y={s.end.y:.6f}",".Z=0.000000",f".WI={wi:.6f}",".WZ=0.000000",""]
        else:
            sw=arc_signed_sweep(s); big=abs(sw)>math.pi+1e-9
            ds=(3 if big else 1) if s.ccw else (2 if big else 0)
            wi=tangent_angle(s,True); wo=tangent_angle(s,False)
            lines += ["KA ",f"X={_num(s.end.x)}",f"Y={_num(s.end.y)}","Z=0",f"DS={ds}",f"R={_num(s.radius)}",f".X={s.end.x:.6f}",f".Y={s.end.y:.6f}",".Z=0.000000",f".I={s.center.x:.6f}",f".J={s.center.y:.6f}",f".DS={ds}",f".R={s.radius:.6f}",f".WI={wi:.6f}",f".WO={wo:.6f}",".WAZ=0.000000",""]
    return idx


def _stock(lines,bsx,bsy,t):
    lines += ["<100 \\WerkStck\\",f'LA="{_num(bsx)}"',f'BR="{_num(bsy)}"',f'DI="{_num(t)}"','FNX="0"','FNY="0"','AX="0"','AY="0"',""]


def _drill(lines,d:VerticalDrill,t:float,extra:float):
    if d.mode is DrillMode.THROUGH:
        depth=t+extra
        default_bm="LS"
    else:
        # Gachi DXF v0.2: VD_B10 means physical depth 10 mm from TOP surface.
        depth=float(d.depth)
        default_bm="SS"
    mode_map={
        DrillPlungeMode.SF: "LS",
        DrillPlungeMode.SFS: "LSL",
        DrillPlungeMode.FFF: "SSS",
    }
    bm=mode_map.get(d.plunge_mode,default_bm)
    lines += ["<102 \\BohrVert\\",f'XA="{_num(d.x)}"',f'YA="{_num(d.y)}"',f'BM="{bm}"',f'TI="{_num(depth)}"',f'DU="{_num(d.diameter)}"','AN="1"','MI="0"','S_="1"','AB="32"','WI="0"','HP="0"','SP="0"','YVE="0"','WW="60,61,62,88,90,91,92,150"','ASG="2"','KAT="Drilling"','MNM="Drilling"','MX="0"','MY="0"','MZ="0"','MXF="1"','MYF="1"','MZF="1"',""]


def _mill_macro(lines,cid,end_idx,op:ContourMill,slot:int,z:float,feed):
    rk={OffsetSide.LEFT:"WRKL",OffsetSide.RIGHT:"WRKR",OffsetSide.CENTER:"NOWRK"}[op.side]
    lines += ["<105 \\Konturfraesen\\",f'EA="{cid}:0"','MDA="TAN"','STUFEN="0"','OSZI="0"','OSZVS="0"','ZSTART="0"','ANZZST="0"',f'RK="{rk}"',f'EE="{cid}:{end_idx}"','MDE="TAN_AB"','EM="0"','RI="1"',f'TNO="{slot}"','SM="0"','S_="STANDARD"',f'F_="{feed}"','AB="0"','AF="0"','VLS="0"','VLE="0"',f'ZA="{_num(z)}"','HP="0"','SP="0"','YVE="0"','WW="1,2,3"','ASG="2"','KG="0"','RP="STANDARD"','RSEL="0"','RWID="0"','KAT="Milling"','MNM="Milling"','MX="0"','MY="0"','MZ="0"','MXF="1"','MYF="1"','MZF="1"',""]


def write_w1(job:Job,profile:MachineProfile,output:str|Path)->Path:
    minx,miny,maxx,maxy=workpiece_bounds(job.workpiece.geometry)
    if abs(minx)>1e-4 or abs(miny)>1e-4:
        raise ValueError(f"W1 prototype: Workpiece должен начинаться в (0,0), сейчас ({minx:.3f},{miny:.3f})")
    bsx,bsy=maxx-minx,maxy-miny
    lines=_header(bsx,bsy,job.workpiece.thickness)

    # WoodWOP contour geometry is declarative and has to exist before milling
    # macros reference it.  This service section does NOT define machining
    # order; executable macros below follow job.operations exactly.
    contour_meta={}
    cid=1
    for op in [o for o in job.operations if isinstance(o,ContourMill)]:
        end=_contour(lines,cid,op.geometry)
        tool=resolve_mill_tool(profile,job.workpiece.material,op.diameter)
        contour_meta[id(op)]=(cid,end,tool)
        cid+=1

    _stock(lines,bsx,bsy,job.workpiece.thickness)

    # Actual operation order is user-controlled in GachiCAM.
    for op in job.operations:
        if isinstance(op,VerticalDrill):
            _drill(lines,op,job.workpiece.thickness,float(profile.data.get("through_drill_extra",1.0)))
        elif isinstance(op,ContourMill):
            cid,end,tool=contour_meta[id(op)]
            for i,z in enumerate(op.passes_z):
                feed=tool.get("feed_first",12) if i==0 and len(op.passes_z)>1 else tool.get("feed_finish",18)
                _mill_macro(lines,cid,end,op,int(tool["slot"]),z,feed)

    lines.append("!")
    out=Path(output); out.write_text("\n".join(lines),encoding="cp1251",errors="replace")
    return out
