"""First drilling-only GachiCAM-DXF to KDT export and KDT inspection DXF.

No guessed tool assignment, no automatic top/back pairing, no silent milling.
"""
from pathlib import Path
import re
import math
from .model import Operation, Panel, Program
from .xmlio import fmt, resolved

WORKPIECE = re.compile(r'^Workpiece_([A-Za-z0-9-]+)_([0-9]+(?:\.[0-9]+)?)$',re.I)


def drill_layer(name, default_face="TOP"):
    """Returns (face, depth, through) or None. B is BLIND, not BACK."""
    s=name.upper()
    m=re.fullmatch(r'VD_(?:(BACK|TOP)_)?(T|B(\d+(?:\.\d+)?))(?:_(?:SF|SFS|FFF))?',s)
    if not m:return None
    face='BACK' if m.group(1)=='BACK' else 'TOP' if m.group(1)=='TOP' else default_face.upper()
    through=m.group(2)=='T'
    depth=None if through else float(m.group(3))
    return face,depth,through


def _rectangle(entity):
    if entity.dxftype()=='LWPOLYLINE':
        if not entity.closed:raise ValueError('Workpiece polyline must be closed')
        pts=[(float(x),float(y)) for x,y in entity.get_points('xy')]
        if any(abs(point[0])>1e-9 for point in entity.get_points('b')):
            raise ValueError('KDT requires rectangular blank, no curved stock edges')
    elif entity.dxftype()=='POLYLINE':
        if not entity.is_closed:raise ValueError('Workpiece polyline must be closed')
        pts=[(float(v.dxf.location.x),float(v.dxf.location.y)) for v in entity.vertices]
    else:raise ValueError(f'Unsupported workpiece geometry {entity.dxftype()}')
    if len(pts)>4 and pts[0]==pts[-1]:pts.pop()
    if len(pts)!=4:raise ValueError('KDT workpiece must be a 4-corner rectangle')
    xmin=min(x for x,y in pts);xmax=max(x for x,y in pts);ymin=min(y for x,y in pts);ymax=max(y for x,y in pts)
    if xmin==xmax or ymin==ymax:raise ValueError('Degenerate workpiece rectangle')
    target={(xmin,ymin),(xmin,ymax),(xmax,ymin),(xmax,ymax)}
    if any(min(math.dist(pt,t) for t in target)>1e-5 for pt in pts):
        raise ValueError('KDT workpiece must be axis-aligned')
    return (xmin,ymin,xmax,ymax)


def from_dxf(path, *, through_extra=None, name=None, coordinate_system=3, material_override=None,
             unqualified_face="TOP", quantity=1):
    """Read GachiCAM DXF (Workpiece_MATERIAL_T, VD_B10 / VD_T circles).

    For through holes a known breakthrough allowance must be provided by caller.
    Existing GachiCAM uses circles for vertical drills. Side defaults TOP.
    New explicit layer for bottom is VD_BACK_B10/VD_BACK_T.
    """
    import ezdxf
    if unqualified_face.upper() not in ('TOP','BACK','BOTH'):
        raise ValueError('unqualified_face must be TOP, BACK or BOTH')
    doc=ezdxf.readfile(str(path)); msp=doc.modelspace()
    stock=[]
    for e in msp:
        match=WORKPIECE.fullmatch(e.dxf.layer)
        if match:stock.append((match,e))
    if len(stock)!=1:raise ValueError(f'Expected exactly one Workpiece_MATERIAL_T outline, got {len(stock)}')
    match,outline=stock[0]; xmin,ymin,xmax,ymax=_rectangle(outline)
    thickness=float(match.group(2));material=material_override or match.group(1)
    p=Panel(length=xmax-xmin,width=ymax-ymin,thickness=thickness,
            name=name or Path(path).stem,material=material,coordinate_system=coordinate_system,quantity=quantity)
    operations=[]
    for e in msp:
        lay=e.dxf.layer
        if WORKPIECE.fullmatch(lay):continue
        if e.dxftype()=='INSERT' and e.dxf.name.upper()=='GC_HDRILL':
            attributes={attr.dxf.tag.upper():attr.dxf.text.strip() for attr in e.attribs}
            qraw=attributes.get('QUADRANT',attributes.get('FACE',''))
            quadrant={'X+':1,'X-':2,'Y+':3,'Y-':4}.get(qraw.upper())
            if quadrant is None:
                try:quadrant=int(qraw)
                except Exception:raise ValueError('GC_HDRILL needs QUADRANT 1..4 or FACE X+/X-/Y+/Y-')
            if quadrant not in (1,2,3,4):raise ValueError('Invalid GC_HDRILL quadrant')
            try:
                depth=float(attributes['DEPTH']);dia=float(attributes.get('DIAMETER',attributes.get('DIA')))
                hole_type=int(attributes.get('HOLETYPE','0'))
            except (KeyError,TypeError,ValueError) as exc:
                raise ValueError('GC_HDRILL needs DEPTH and DIAMETER as numeric attributes') from exc
            x=float(e.dxf.insert.x)-xmin;y=float(e.dxf.insert.y)-ymin
            zz=float(e.dxf.insert.z)
            if not (0<=zz<=p.thickness and depth>0 and dia>0):
                raise ValueError('Invalid GC_HDRILL Z, diameter or depth')
            diff={1:abs(x-p.length),2:abs(x),3:abs(y-p.width),4:abs(y)}[quadrant]
            if diff>0.001 or not (-0.001<=x<=p.length+0.001 and -0.001<=y<=p.width+0.001):
                raise ValueError('GC_HDRILL quadrant disagrees with specified panel edge')
            operations.append(Operation(2,{'HoleType':str(hole_type),'X1':fmt(x),'Y1':fmt(y),
                                           'Z1':fmt(zz),'Quadrant':str(quadrant),
                                           'Depth':fmt(depth),'Diameter':fmt(dia),'Enable':'1'}))
            continue
        spec=drill_layer(lay,unqualified_face)

        if spec is None:
            if lay.upper().startswith(('F_','VD_','HD_','GC_')):
                raise ValueError(f'Unsupported machining layer {lay!r} in KDT drilling export. No silent omission.')
            continue
        if e.dxftype()!='CIRCLE':
            raise ValueError(f'KDT vertical drilling needs CIRCLE entity, got {e.dxftype()} in {lay}')
        face,depth,through=spec
        if through:
            if through_extra is None:
                raise ValueError('VD_T through hole needs explicit --through-extra (not inferred from XML examples)')
            if not (0 <= through_extra <= 20):raise ValueError('Invalid breakthrough allowance')
            depth=p.thickness+through_extra
        if depth<=0:raise ValueError(f'Invalid hole depth on {lay}')
        x=float(e.dxf.center.x)-xmin;y=float(e.dxf.center.y)-ymin
        diameter=2*float(e.dxf.radius)
        if not (diameter>0 and -1e-5<=x<=p.length+1e-5 and -1e-5<=y<=p.width+1e-5):
            raise ValueError(f'Hole outside panel / invalid diameter in layer {lay}')
        faces=('TOP','BACK') if face=='BOTH' else (face,)
        for single_face in faces:
            ty=1 if single_face=='TOP' else 8
            operations.append(Operation(ty,{'HoleType':'0', 'X1':fmt(x),'Y1':fmt(y),
                                            'Depth':fmt(depth),'Diameter':fmt(diameter),'Enable':'1'}))
    if not operations:raise ValueError('No KDT drilling operations found; refusing empty output')
    return Program(p,operations)


def to_preview_dxf(program, path):
    """Generate diagnostic DXF with vertical holes, horizontal mouth markers and arcs/circles.

    Not a production DXF; layering is by KDT type and extra text for horizontal holes.
    """
    import ezdxf
    d=ezdxf.new('R2010');m=d.modelspace();p=program.panel
    for lay,color in [('KDT_PANEL',7),('KDT_TOP',3),('KDT_BACK',5),('KDT_HORIZONTAL',2),
                      ('KDT_FRONT_ARC',4),('KDT_BACK_ARC',6),('KDT_FRONT_CIRCLE',4),('KDT_BACK_CIRCLE',6)]:
        d.layers.new(lay,dxfattribs={'color':color})
    m.add_lwpolyline([(0,0),(p.length,0),(p.length,p.width),(0,p.width)],close=True,dxfattribs={'layer':'KDT_PANEL'})
    for op in program.operations:
        t=op.type_no
        if t in (1,8):
            x=resolved(op,p,'X1');y=resolved(op,p,'Y1');dia=resolved(op,p,'Diameter')
            m.add_circle((x,y),dia/2,dxfattribs={'layer':'KDT_TOP' if t==1 else 'KDT_BACK'})
        elif t==2:
            x=resolved(op,p,'X1');y=resolved(op,p,'Y1')
            m.add_point((x,y),dxfattribs={'layer':'KDT_HORIZONTAL'})
        elif t in (5,15):
            m.add_circle((resolved(op,p,'CenterX'),resolved(op,p,'CenterY')),
                         resolved(op,p,'Radius'),dxfattribs={'layer':'KDT_FRONT_CIRCLE' if t==5 else 'KDT_BACK_CIRCLE'})
        elif t in (4,14):
            # An arc is represented by start/end markers only: center/Direction need independent verification.
            for xkey,ykey in [('StartX','StartY'),('EndX','EndY')]:
                m.add_point((resolved(op,p,xkey),resolved(op,p,ykey)),
                            dxfattribs={'layer':'KDT_FRONT_ARC' if t==4 else 'KDT_BACK_ARC'})
    d.saveas(str(path))
