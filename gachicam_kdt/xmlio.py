"""KDTPanelFormat XML serializer/parser; safe arithmetic expressions for review."""
import ast
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import operator
from .model import Operation, Panel, Program

try:
    from defusedxml import ElementTree as SAFE_ET
except ImportError:
    SAFE_ET = None

_FIELD_ORDER = ('TypeNo', 'TypeName', 'HoleType', 'X1', 'Y1', 'Z1', 'Quadrant',
                'StartX', 'StartY', 'EndX', 'EndY', 'CenterX', 'CenterY',
                'Radius', 'Direction', 'Correction', 'Width', 'ToolName', 'Empty',
                'Depth', 'Diameter', 'Enable', 'UseDZ', 'StartZ', 'EndZ', 'CenterZ')


def number(s: str, variables=None) -> float:
    """Evaluate KDT numeric coordinate, e.g. 'L-(34)' or 'W-(25)'. No eval()."""
    variables = variables or {}
    if s is None or len(s) > 200:
        raise ValueError('Invalid numeric field')
    try:
        v = float(s)
    except ValueError:
        binary = {ast.Add: operator.add, ast.Sub: operator.sub,
                  ast.Mult: operator.mul, ast.Div: operator.truediv}
        unary = {ast.UAdd: operator.pos, ast.USub: operator.neg}
        node = ast.parse(s.strip(), mode='eval').body
        def walk(t, depth=0):
            if depth > 12:
                raise ValueError('Expression nesting too deep')
            if isinstance(t, ast.Constant) and type(t.value) in (int, float):
                return float(t.value)
            if isinstance(t, ast.Name) and t.id in variables:
                return float(variables[t.id])
            if isinstance(t, ast.BinOp) and type(t.op) in binary:
                return binary[type(t.op)](walk(t.left, depth+1), walk(t.right, depth+1))
            if isinstance(t, ast.UnaryOp) and type(t.op) in unary:
                return unary[type(t.op)](walk(t.operand, depth+1))
            raise ValueError(f'Unsupported KDT expression {s!r}')
        v = walk(node)
    if not math.isfinite(v) or abs(v) > 1e8:
        raise ValueError('Nonfinite/overflow coordinate')
    return v


def fmt(v):
    return f'{float(v):.6f}'.rstrip('0').rstrip('.') if '.' in f'{float(v):.6f}' else f'{float(v):.6f}'


def _sub(parent, tag, value):
    el = ET.SubElement(parent, tag)
    el.text = str(value)
    return el


def to_tree(program: Program):
    p = program.panel
    root = ET.Element('KDTPanelFormat')
    panel = ET.SubElement(root, 'PANEL')
    for k,v in [('CoordinateSystem', p.coordinate_system),('PanelLength',fmt(p.length)),
                ('PanelWidth',fmt(p.width)),('PanelThickness',fmt(p.thickness)),
                ('PanelName',p.name),('PanelOrderName',p.order_name),
                ('PanelMaterial',p.material),('PanelTexture',p.texture),
                ('PanelQuantity',p.quantity),('Inch',p.inch)]:
        _sub(panel,k,v)
    pars = ET.SubElement(panel,'Params')
    for key,val,comment in [('L',p.length,'Длина заготовки'),('W',p.width,'Ширина заготовки'),
                             ('T',p.thickness,'Толщина заготовки')]:
        ET.SubElement(pars,'Param',{'Key':key,'Value':fmt(val),'Comment':comment})
    for op in program.operations:
        cad = ET.SubElement(root,'CAD')
        _sub(cad,'TypeNo',op.type_no)
        _sub(cad,'TypeName',op.fields.get('TypeName',op.kind))
        for key in _FIELD_ORDER:
            if key in ('TypeNo','TypeName'):continue
            if key in op.fields:_sub(cad,key,op.fields[key])
        for key,val in op.fields.items():
            if key not in _FIELD_ORDER:_sub(cad,key,val)
    ET.indent(root,space=' ')
    return ET.ElementTree(root)


def xml_bytes(program: Program):
    root=to_tree(program)
    import io
    buffer=io.BytesIO()
    root.write(buffer,encoding='utf-8',xml_declaration=False)
    return buffer.getvalue()+b'\n'


def save(program: Program, path):
    Path(path).write_bytes(xml_bytes(program))


def loads(source: bytes | str):
    """Parse untrusted XML; reject DTD/entities and bad size. Does not deduplicate faces."""
    if isinstance(source,str):source=source.encode('utf-8')
    if len(source)>20_000_000 or b'<!DOCTYPE' in source.upper() or b'<!ENTITY' in source.upper():
        raise ValueError('Unsafe or oversized XML')
    parser=SAFE_ET if SAFE_ET is not None else ET
    root=parser.fromstring(source)
    if root.tag != 'KDTPanelFormat':raise ValueError('Expected KDTPanelFormat root')
    pan=root.find('PANEL')
    if pan is None:raise ValueError('Missing PANEL')
    def value(k,default=None):
        v=pan.findtext(k)
        return v if v is not None else default
    p=Panel(length=number(value('PanelLength')), width=number(value('PanelWidth')),
            thickness=number(value('PanelThickness')),name=value('PanelName','Panel'),
            order_name=value('PanelOrderName',''),material=value('PanelMaterial',''),
            quantity=int(value('PanelQuantity','1')),coordinate_system=int(value('CoordinateSystem','3')),
            texture=int(value('PanelTexture','0')),inch=int(value('Inch','0')))
    ops=[]
    for cad in root.findall('CAD'):
        fields={el.tag:(el.text or '') for el in cad}
        if 'TypeNo' not in fields:raise ValueError('CAD without TypeNo')
        ty=int(fields.pop('TypeNo'))
        ops.append(Operation(ty,fields))
    return Program(panel=p, operations=ops)


def load(path):
    return loads(Path(path).read_bytes())


def resolved(op: Operation, panel: Panel, field: str):
    return number(op.fields.get(field),{'L':panel.length,'W':panel.width,'T':panel.thickness})


def signature(program):
    """Semantic equality for XML roundtrip (ignore whitespace and order of tags)."""
    p=program.panel
    return (p.length,p.width,p.thickness,p.name,p.material,p.quantity,p.coordinate_system,
            p.texture,p.inch,p.order_name, tuple((op.type_no,tuple(sorted({'TypeName':op.kind,**op.fields}.items())))
                                                for op in program.operations))
