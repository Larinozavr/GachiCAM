"""Stable mapping-based interface for a future GachiCAM Job → KDT postprocessor.

The host must resolve drilling technology and required face first. Unknown operations fail.
"""
from collections.abc import Mapping
from .model import Panel, Operation, Program
from .xmlio import fmt

def from_cam_operations(panel: Panel, operations, *, through_extra=None):
    """Create KDT program from neutral dictionaries (no guessed tool numbers).

    Supported: {'kind':'vertical','face':'top|back','x','y','diameter','depth','through'}
               {'kind':'horizontal','quadrant':1..4,'x','y','z','diameter','depth'}
    If through, depth ignored and explicit through_extra required.
    """
    out=[]
    for i,item in enumerate(operations,1):
        if not isinstance(item,Mapping):raise ValueError(f'Operation #{i} must be a mapping')
        typ=item.get('kind')
        if typ not in ('vertical','horizontal'):
            raise ValueError(f'Operation #{i}: unsupported KDT operation {typ!r}')
        try:
            x=float(item['x']);y=float(item['y']);dia=float(item['diameter'])
        except (KeyError,TypeError,ValueError) as e:
            raise ValueError(f'Operation #{i}: invalid X/Y/diameter') from e
        if dia<=0 or not (0<=x<=panel.length and 0<=y<=panel.width):
            raise ValueError(f'Operation #{i}: invalid diameter or position')
        if typ=='vertical':
            face=item.get('face','top').lower()
            if face not in ('top','back'):raise ValueError(f'Operation #{i}: face must be top or back')
            if item.get('through',False):
                if through_extra is None:raise ValueError('Through drilling needs explicit through_extra')
                depth=panel.thickness+through_extra
            else:depth=float(item['depth'])
            if depth<=0:raise ValueError(f'Operation #{i}: invalid depth')
            fields={'X1':fmt(x),'Y1':fmt(y),'Diameter':fmt(dia),'Depth':fmt(depth),
                    'Enable':'1','HoleType':str(item.get('hole_type',0))}
            out.append(Operation(1 if face=='top' else 8,fields))
        else:
            q=int(item['quadrant']);z=float(item['z']);depth=float(item['depth'])
            if q not in (1,2,3,4) or depth<=0 or not (0<=z<=panel.thickness):
                raise ValueError(f'Operation #{i}: invalid horizontal drilling parameters')
            boundary={1:abs(x-panel.length),2:abs(x),3:abs(y-panel.width),4:abs(y)}[q]
            if boundary>0.001:raise ValueError(f'Operation #{i}: quadrant does not match edge')
            fields={'X1':fmt(x),'Y1':fmt(y),'Z1':fmt(z),'Quadrant':str(q),
                    'Depth':fmt(depth),'Diameter':fmt(dia),'Enable':'1','HoleType':str(item.get('hole_type',0))}
            out.append(Operation(2,fields))
    if not out:raise ValueError('No supported KDT operations')
    return Program(panel,out)
