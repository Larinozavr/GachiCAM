"""Machine-family CNC regression tests against representative field program syntax."""
from __future__ import annotations
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os
import re
import unittest
import yaml

from gachicam.app import generate_job
from gachicam.domain.model import ContourMill, VerticalDrill, DrillMode
from gachicam.geometry.primitives import Point, Line, Arc
from gachicam.geometry.transforms import transform_from_profile
from gachicam.importers.dxf import load_job
from gachicam.library.store import default_library, load_library, save_library
from gachicam.planning.profiles import load_profiles

ROOT=Path(__file__).resolve().parents[1]

class AdditionalMachineTests(unittest.TestCase):
    def base_job(self):
        job=load_job(ROOT/'examples'/'gachicam_example.dxf')
        mill=next(o for o in job.operations if isinstance(o,ContourMill))
        return job, replace(job,operations=(mill,))

    def test_w5_w3_w4_clockwise_and_w6_normal(self):
        job,_=self.base_job()
        prof=load_profiles()
        for mid in ('W3','W4','W5'):
            tr=transform_from_profile(prof[mid].data,job.workpiece.geometry)
            self.assertAlmostEqual(tr.determinant,1)
            self.assertEqual((tr.point(Point(0,0)).x,tr.point(Point(0,0)).y),(0,300))
            self.assertEqual((tr.point(Point(300,150)).x,tr.point(Point(300,150)).y),(150,0))
            self.assertTrue(tr.segment(Arc(Point(1,0),Point(0,1),Point(0,0),1,True)).ccw)
        self.assertEqual(transform_from_profile(prof['W6'].data,job.workpiece.geometry).point(Point(23,42)),Point(23,42))

    def test_machine_dialects_mill_and_z_origins(self):
        job, mill_job=self.base_job()
        with TemporaryDirectory() as td:
            paths=generate_job(mill_job,td,('W1','W3','W4','W5','W6'))
            self.assertEqual(set(paths),{'W1','W3','W4','W5','W6'})
            w3=paths['W3'].read_text()
            w4=paths['W4'].read_text()
            w6=paths['W6'].read_text()
            w5=paths['W5'].read_text()
        for text in (w3,w6):
            self.assertIn('(GTO,EXCT,E49=2)',text)
            self.assertIn('M02\n"EXCT"\nN100 G90',text)
            self.assertIn('"EXCT"',text)
            self.assertIn('"EXIT"',text)
            self.assertIn('N',text)
            self.assertIn('M06 T1',text)
            self.assertIn('M03 S22000',text)
            self.assertIn('G1 Z-16.3 F2000',text)
            self.assertIn(' R',text) # real arcs, not line tessellation
            self.assertNotIn('G41',text)
            self.assertNotIn('G42',text)
            self.assertRegex(text,r'(?m)^N\d+ G3?\d?\b')
        self.assertIn('#E11=150',w3)
        self.assertIn('#E12=300',w3)
        self.assertIn('#E11=300',w6)
        self.assertIn('#E12=150',w6)
        self.assertIn('N10 G90',w4)
        self.assertIn('M143',w4)
        self.assertIn('M142',w4)
        self.assertIn('N60 (UAO,1)',w4)
        self.assertIn('G1 Z-0.3 F2000',w4)
        self.assertNotIn('#E11=',w4)
        self.assertNotIn('"EXCT"',w4)
        self.assertIn('XY=rotate_90_cw_fit',w5)
        self.assertNotIn('rotate_90_ccw_fit',w5)
        self.assertNotIn('G41',w3)

    def test_drill_unknown_tools_hard_fail_and_no_guess(self):
        job,_=self.base_job()
        drill=next(o for o in job.operations if isinstance(o,VerticalDrill))
        job=replace(job,operations=(drill,))
        with TemporaryDirectory() as td:
            for mid in ('W3','W4','W6'):
                with self.subTest(mid=mid):
                    with self.assertRaisesRegex(ValueError,'отсутствует в библиотеке'):
                        generate_job(job,td,(mid,))

    def test_technologist_mapped_drill_z_and_group(self):
        job,_=self.base_job()
        drill=next(o for o in job.operations if isinstance(o,VerticalDrill))
        two=replace(drill,mode=DrillMode.BLIND,depth=2.0,diameter=25.,plunge_mode=None)
        three=replace(two,x=105.)
        four=replace(two,mode=DrillMode.THROUGH,depth=None)
        job=replace(job,operations=(two,three,four))
        with TemporaryDirectory() as libdir,patch.dict(os.environ,{'GACHICAM_LIBRARY_DIR':libdir}):
            lib=load_library()
            for mid in ('W3','W4','W6'):
                lib.tools['machines'][mid]['drills'].append({'diameter':25.0,'slot':29})
                lib.presets['machines'][mid]['drilling'].append({'diameter':25.0,'speed':8000,'feed':3000})
            save_library(lib)
            with TemporaryDirectory() as td:
                files=generate_job(job,td,('W3','W4','W6'))
                outputs={m: p.read_text() for m,p in files.items()}
            for mid,s in outputs.items():
                self.assertEqual(s.count('M63 T29'),2)  # blind run, through run
                self.assertEqual(s.count('G81 Z') if mid!='W4' else s.count('G81 Z'),2)
                if mid=='W4':
                    self.assertIn('G81 Z14 R20 F3000',s) # bottom zero: t16-d2
                    self.assertIn('G81 Z-0.3 R20 F3000',s)
                else:
                    self.assertIn('G81 Z-2 R20 F3000',s) # top zero
                    self.assertIn('G81 Z-17 R20 F3000',s)

    def test_v08_user_library_migrates_without_losing_old_values(self):
        defaults=ROOT/'gachicam/library/defaults'
        with TemporaryDirectory() as td:
            root=Path(td)
            for name in ('tools.yaml','presets.yaml','materials.yaml'):
                data=yaml.safe_load((defaults/name).read_text(encoding='utf-8'))
                if 'machines' in data:
                    data['machines']={k:v for k,v in data['machines'].items() if k in {'W1','W5'}}
                if name=='presets.yaml':
                    data['machines']['W5']['milling'][0]['feed']=12345
                (root/name).write_text(yaml.safe_dump(data,allow_unicode=True,sort_keys=False),encoding='utf-8')
            migrated=load_library(root)
            self.assertEqual(migrated.presets['machines']['W5']['milling'][0]['feed'],12345)
            self.assertEqual(set(migrated.tools['machines']),{'W1','W3','W4','W5','W6'})
            self.assertEqual(set(migrated.presets['machines']),{'W1','W3','W4','W5','W6'})
            self.assertGreaterEqual(len(list(root.glob('*.bak'))),2)
            before={(root/n).read_bytes() for n in ('tools.yaml','presets.yaml')}
            load_library(root)
            after={(root/n).read_bytes() for n in ('tools.yaml','presets.yaml')}
            self.assertEqual(before,after) # no rewriting on every app launch

if __name__=='__main__':unittest.main()
