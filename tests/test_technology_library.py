"""v0.8 integration: editable technology must influence both real NC writers."""
from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gachicam.app import generate
from gachicam.library.store import (
    LibraryError, default_library, effective_machine_tools, load_library,
    save_library, validate_library,
)
from gachicam.planning.profiles import load_profiles, resolve_mill_tool

ROOT=Path(__file__).resolve().parents[1]
EXAMPLE=ROOT/'examples'/'gachicam_example.dxf'


class LibraryTests(unittest.TestCase):
    def test_default_matches_machine_speeds_without_changing_legacy_programs(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'GACHICAM_LIBRARY_DIR':td}):
            library=load_library()
            self.assertEqual(library.presets['machines']['W1']['milling'][0]['feed_first'],12)
            self.assertEqual(library.presets['machines']['W5']['milling'][0]['speed'],18000)
            profiles=load_profiles()
            t=resolve_mill_tool(profiles['W5'],'DSP',12.0)
            self.assertEqual((t['slot'],t['speed'],t['feed'],t['plunge']),(1,18000,20000,3000))
            t=resolve_mill_tool(profiles['W5'],'MDF',12.0)
            self.assertEqual((t['slot'],t['speed']),(4,22000))
            with tempfile.TemporaryDirectory() as out:
                _,files=generate(EXAMPLE,out,['W1','W5'])
                w1=files['W1'].read_text(encoding='cp1251')
                w5=files['W5'].read_text(encoding='utf-8')
            self.assertIn('F_="12"',w1)
            self.assertIn('F_="18"',w1)
            self.assertIn('M03 S18000',w5)
            self.assertIn(' F20000',w5)
            self.assertIn('M13 S8000',w5)
            self.assertFalse(any(line.strip().startswith(';') for line in w5.splitlines()))
            self.assertTrue((Path(td)/'tools.yaml').is_file())
            self.assertTrue((Path(td)/'presets.yaml').is_file())

    def test_change_save_reload_and_output_W1_W5(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'GACHICAM_LIBRARY_DIR':td}):
            lib=load_library()
            w5=lib.presets['machines']['W5']
            w5['milling'][0].update(slot=11,speed=16000,feed=15000,plunge=2100)
            lib.tools['machines']['W5']['mills'][0]['slot']=11
            w5['drilling'][0].update(speed=7200,feed=2500)
            w1=lib.presets['machines']['W1']
            w1['milling'][0].update(feed_first=9,feed_finish=15)
            save_library(lib)
            saved=load_library()
            self.assertEqual(saved.presets['machines']['W5']['milling'][0]['speed'],16000)
            with tempfile.TemporaryDirectory() as out:
                _,files=generate(EXAMPLE,out,['W1','W5'])
                w1_nc=files['W1'].read_text(encoding='cp1251')
                w5_nc=files['W5'].read_text(encoding='utf-8')
            self.assertIn('F_="9"',w1_nc)
            self.assertIn('F_="15"',w1_nc)
            self.assertIn('M06 T11',w5_nc)
            self.assertIn('G41 D11',w5_nc)
            self.assertIn('M03 S16000',w5_nc)
            self.assertIn(' F15000',w5_nc)
            self.assertIn(' F2100',w5_nc)
            self.assertNotIn('M03 S18000',w5_nc)
            self.assertFalse(any(line.strip().startswith(';') for line in w5_nc.splitlines()))
            self.assertEqual(load_profiles()['W5'].data['drill_tools'][4.0]['speed'],7200)
            self.assertEqual(load_profiles()['W5'].data['drill_tools'][4.0]['feed'],2500)
            backups=list(Path(td).glob('*.bak'))
            self.assertEqual(len(backups),2)
            self.assertTrue(all(p.stat().st_size>0 for p in backups))

    def test_invalid_library_rejected_without_overwriting_files(self):
        with tempfile.TemporaryDirectory() as td:
            lib=load_library(Path(td))
            original=(Path(td)/'presets.yaml').read_bytes()
            lib.presets['machines']['W5']['milling'][0]['feed']=0
            with self.assertRaises(LibraryError): save_library(lib)
            self.assertEqual(original,(Path(td)/'presets.yaml').read_bytes())
            lib=load_library(Path(td))
            lib.presets['machines']['W5']['milling'].pop(0)
            with self.assertRaises(LibraryError):validate_library(lib)

    def test_corrupt_user_file_not_silently_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            load_library(Path(td))
            path=Path(td)/'tools.yaml'
            path.write_text('not: [valid',encoding='utf-8')
            with self.assertRaises(LibraryError): load_library(Path(td))
            self.assertEqual(path.read_text(encoding='utf-8'),'not: [valid')

    def test_separate_material_presets_same_physical_slot(self):
        lib=default_library().copy()
        w5=lib.presets['machines']['W5']
        hdf=next(p for p in w5['milling'] if p['slot']==4 and p['material']=='HDF')
        hdf['speed']=13500
        validate_library(lib)
        mills,_=effective_machine_tools(lib,'W5')
        self.assertEqual(next(m for m in mills if m['slot']==4 and m['materials']==['HDF'])['speed'],13500)
        self.assertEqual(next(m for m in mills if m['slot']==4 and m['materials']==['MDF'])['speed'],22000)

    def test_material_catalog_change_and_unknown_material_validation(self):
        lib=default_library().copy()
        lib.materials['materials'].append({'code':'PLY','name':'Фанера'})
        lib.tools['machines']['W5']['mills'][0]['materials'].append('PLY')
        lib.presets['machines']['W5']['milling'].append({
            'slot':1,'material':'PLY','speed':16000,'feed':12000,'plunge':2000})
        validate_library(lib)
        with tempfile.TemporaryDirectory() as td:
            lib.directory=Path(td)
            save_library(lib)
            restored=load_library(Path(td))
            self.assertIn('PLY',[m['code'] for m in restored.materials['materials']])
        lib.materials['materials'].pop()
        with self.assertRaises(LibraryError): validate_library(lib)

    def test_detect_ambiguous_tools(self):
        lib=default_library().copy()
        lib.tools['machines']['W5']['mills'].append({'slot':99,'diameter':12.0,'materials':['DSP']})
        lib.presets['machines']['W5']['milling'].append({'slot':99,'material':'DSP','speed':10000,'feed':1000,'plunge':500})
        with self.assertRaises(LibraryError): validate_library(lib)

    def test_lead_preset_persists_but_not_applied_v08(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'GACHICAM_LIBRARY_DIR':td}):
            with tempfile.TemporaryDirectory() as out:
                _,files=generate(EXAMPLE,out,['W1','W5'])
                baseline={name:path.read_bytes() for name,path in files.items()}
                lib=load_library()
                lib.presets['machines']['W5']['lead_in']={'strategy':'vertical','length_factor':4.0}
                save_library(lib)
                self.assertEqual(load_library().presets['machines']['W5']['lead_in']['strategy'],'vertical')
                _,files=generate(EXAMPLE,out,['W1','W5'])
                self.assertEqual(baseline,{name:path.read_bytes() for name,path in files.items()})


if __name__=='__main__':unittest.main()
