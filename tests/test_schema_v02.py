import unittest
from pathlib import Path

from gachicam.domain.model import ContourMill, VerticalDrill, DrillMode, DrillPlungeMode
from gachicam.importers.dxf import load_job

ROOT=Path(__file__).resolve().parents[1]


class SchemaV02Tests(unittest.TestCase):
    def test_repeated_z_tokens_and_drill_depth_modes(self):
        job=load_job(ROOT/'examples'/'gachicam_example.dxf')
        mill=next(o for o in job.operations if isinstance(o,ContourMill))
        self.assertEqual(mill.passes_z,(10.0,5.0,-0.3))
        drills=[o for o in job.operations if isinstance(o,VerticalDrill)]
        through=next(d for d in drills if d.mode is DrillMode.THROUGH)
        blind=next(d for d in drills if d.mode is DrillMode.BLIND)
        self.assertIsNone(through.depth)
        self.assertEqual(through.plunge_mode,DrillPlungeMode.SFS)
        self.assertEqual(blind.depth,8.0)
        self.assertEqual(blind.plunge_mode,DrillPlungeMode.FFF)


if __name__=='__main__': unittest.main()
