"""KDT CLI. Example: python -m gachicam_kdt audit DSPL_16_18.zip --csv audit.csv"""
import argparse
from pathlib import Path
import sys
from .xmlio import load, save, xml_bytes, loads, signature
from .dxf import from_dxf, to_preview_dxf
from .audit import audit, save_csv


def main(argv=None):
    parser=argparse.ArgumentParser(prog='gachicam-kdt',description='GachiCAM KDT adapter: XML audit and safe drilling bridge')
    commands=parser.add_subparsers(dest='action',required=True)
    a=commands.add_parser('audit',help='Inspect XML / ZIP / directory, optional CSV report')
    a.add_argument('source');a.add_argument('--csv');a.add_argument('--max-issues',type=int,default=12)
    a=commands.add_parser('to-dxf',help='KDT XML → diagnostic DXF for visualization')
    a.add_argument('source');a.add_argument('output')
    a=commands.add_parser('from-dxf',help='GachiCAM drilling DXF → KDT XML')
    a.add_argument('source');a.add_argument('output');a.add_argument('--through-extra',type=float,default=None,
                                 help='Explicit through-drilling breakthrough allowance, mm')
    a.add_argument('--coord',type=int,default=3,help='KDT CoordinateSystem, 3 in supplied corpus')
    a.add_argument('--unqualified-face',choices=['top','back','both'],default='top')
    a.add_argument('--quantity',type=int,default=1)
    a=commands.add_parser('batch-from-dxf',help='Convert all DXFs from folder; report per-file errors')
    a.add_argument('source_dir');a.add_argument('output_dir');a.add_argument('--through-extra',type=float,default=None)
    a.add_argument('--coord',type=int,default=3);a.add_argument('--unqualified-face',choices=['top','back','both'],default='top')
    a.add_argument('--quantity',type=int,default=1)
    a=commands.add_parser('roundtrip',help='Rewrite KDT XML preserving all recognized operation types')
    a.add_argument('source');a.add_argument('output')
    a=commands.add_parser('gui',help='Launch optional PyQt6 panel')
    args=parser.parse_args(argv)
    try:
        if args.action=='audit':
            rows,totals,issues=audit(args.source)
            print(f'Programs: {len(rows)} | Operations: {sum(totals.values())}')
            print('Type counts: '+', '.join(f'{k}={v}' for k,v in sorted(totals.items())))
            print(f'Horizontal quadrant diagnostics: {len(issues)}')
            for issue in issues[:args.max_issues]:print('WARN',issue)
            if args.csv:save_csv(rows,args.csv);print('CSV',args.csv)
        elif args.action=='to-dxf':
            to_preview_dxf(load(args.source),args.output)
            print('Diagnostic DXF (not manufacturing input):',args.output)
        elif args.action=='from-dxf':
            p=from_dxf(args.source,through_extra=args.through_extra,coordinate_system=args.coord,
                       unqualified_face=args.unqualified_face,quantity=args.quantity)
            save(p,args.output)
            print(f'KDT XML: {args.output} | {len(p.operations)} operations')
        elif args.action=='batch-from-dxf':
            root=Path(args.source_dir);target=Path(args.output_dir)
            if not root.is_dir():raise ValueError('source_dir is not a directory')
            files=sorted(root.glob('*.dxf'))
            if not files:raise ValueError('No DXF files in source directory')
            target.mkdir(parents=True,exist_ok=True)
            ok=0;errors=0
            for source in files:
                try:
                    p=from_dxf(source,through_extra=args.through_extra,coordinate_system=args.coord,
                               unqualified_face=args.unqualified_face,quantity=args.quantity)
                    save(p,target/(source.stem+'.xml'));ok+=1
                except Exception as ex:
                    errors+=1;print(f'FAILED {source.name}: {ex}',file=sys.stderr)
            print(f'Converted {ok}, failed {errors}, total {len(files)}')
            return 0 if errors==0 else 2
        elif args.action=='roundtrip':
            p=load(args.source); out=xml_bytes(p)
            if signature(loads(out))!=signature(p):raise ValueError('Roundtrip data mismatch')
            Path(args.output).write_bytes(out)
            print(f'Roundtrip XML: {args.output} | {len(p.operations)} operations')
        elif args.action=='gui':
            from .qt_panel import main as gui_main
            return gui_main()
        return 0
    except Exception as ex:
        print('ERROR:',ex,file=sys.stderr)
        return 2
