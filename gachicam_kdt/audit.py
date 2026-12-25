"""Read-only XML corpus audit; works directly with source ZIP without extraction."""
import csv
from collections import Counter
from pathlib import Path
import zipfile
from .xmlio import loads, load, resolved


def iter_programs(path):
    path=Path(path)
    if path.is_file() and path.suffix.lower()=='.zip':
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.filename.lower().endswith('.xml') and not info.is_dir():
                    if info.file_size>20_000_000:raise ValueError('Oversized archive entry')
                    yield info.filename, loads(z.read(info))
    elif path.is_file():
        yield path.name, load(path)
    elif path.is_dir():
        for item in sorted(path.rglob('*.xml')):
            yield str(item.relative_to(path)),load(item)
    else:raise ValueError('Pass KDT XML, ZIP or folder')


def audit(path):
    rows=[]; totals=Counter(); issues=[]
    for name,program in iter_programs(path):
        types=Counter(op.type_no for op in program.operations)
        row={'name':name,'length':program.panel.length,'width':program.panel.width,
             'thickness':program.panel.thickness,'panel_name':program.panel.name,
             'operations':len(program.operations),**{f'type_{ty}':types[ty] for ty in (1,8,2,4,14,5,15)}}
        rows.append(row)
        totals.update(types)
        # Confirm horizontal quadrants and boundary locations seen in sample corpus.
        for i,op in enumerate(program.operations):
            if op.type_no!=2:continue
            try:
                q=int(op.fields['Quadrant']);x=resolved(op,program.panel,'X1');y=resolved(op,program.panel,'Y1');
                b={1:abs(x-program.panel.length),2:abs(x),3:abs(y-program.panel.width),4:abs(y)}.get(q,999)
                if b>1e-4:issues.append(f'{name}: CAD#{i+1} Quadrant {q} does not match panel boundary')
            except Exception as ex:issues.append(f'{name}: CAD#{i+1}: {ex}')
    return rows,totals,issues


def save_csv(rows,path):
    columns=['name','panel_name','length','width','thickness','operations','type_1','type_8',
             'type_2','type_4','type_14','type_5','type_15']
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns);w.writeheader();w.writerows(rows)
