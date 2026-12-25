"""Real main-app model integration tests: no Qt required."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gachicam.domain.model import ContourMill, VerticalDrill, DrillMode
from gachicam.importers.dxf import load_job
from gachicam_kdt.gachi_job import from_gachicam_job
from gachicam_kdt.xmlio import xml_bytes, loads, signature

ROOT=Path(__file__).resolve().parents[1]

class KDTGachiIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.job=load_job(ROOT/'examples/gachicam_example.dxf')
        self.drills=tuple(o for o in self.job.operations if isinstance(o,VerticalDrill))
        self.mills=tuple(o for o in self.job.operations if isinstance(o,ContourMill))

    def test_queue_order_is_exported_and_reorder_changes_xml(self):
        self.assertGreaterEqual(len(self.drills),2)
        job=replace(self.job,operations=self.drills)
        base=from_gachicam_job(job,through_extra=1.0)
        reversed_job=replace(job,operations=tuple(reversed(self.drills)))
        changed=from_gachicam_job(reversed_job,through_extra=1.0)
        self.assertNotEqual([x.fields['X1']+':'+x.fields['Y1'] for x in base.operations],
                            [x.fields['X1']+':'+x.fields['Y1'] for x in changed.operations])
        self.assertEqual([x.fields['Diameter'] for x in changed.operations],
                         [str(float(x.diameter)).rstrip('0').rstrip('.') for x in reversed(self.drills)])
        self.assertEqual(signature(changed),signature(loads(xml_bytes(changed))))

    def test_milling_never_disappears_in_kdt_xml(self):
        with self.assertRaisesRegex(ValueError,'фрезеровка'):
            from_gachicam_job(self.job,through_extra=1.)

    def test_through_needs_explicit_extra_and_face_can_be_back(self):
        through=replace(self.drills[0],mode=DrillMode.THROUGH,depth=None)
        job=replace(self.job,operations=(through,))
        with self.assertRaisesRegex(ValueError,'through_extra'):
            from_gachicam_job(job)
        result=from_gachicam_job(job,through_extra=0,face='BACK')
        self.assertEqual(result.operations[0].type_no,8)
        self.assertEqual(float(result.operations[0].fields['Depth']),self.job.workpiece.thickness)
        self.assertEqual(len(result.operations),1)

    def test_wrong_face_and_missing_drill_rejected(self):
        job=replace(self.job,operations=self.drills)
        with self.assertRaisesRegex(ValueError,'TOP либо BACK'):
            from_gachicam_job(job,face='BOTH',through_extra=1)
        with self.assertRaisesRegex(ValueError,'неизвестные'):
            from_gachicam_job(replace(job,diagnostics=("Неизвестный слой 'KDT_HORIZONTAL'",)),through_extra=1)

    def test_example_dxf_panel_rect_coordinates(self):
        job=replace(self.job,operations=self.drills)
        p=from_gachicam_job(job,through_extra=1)
        self.assertEqual((p.panel.length,p.panel.width,p.panel.thickness),(300,150,16))
        for op in p.operations:
            self.assertTrue(0<=float(op.fields['X1'])<=p.panel.length)
            self.assertTrue(0<=float(op.fields['Y1'])<=p.panel.width)

if __name__=='__main__':unittest.main()
