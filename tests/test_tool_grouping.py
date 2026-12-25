"""Regression: manual/DXF order, one-click groups, real W1/W5 NC order."""
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path

from gachicam.app import generate_job
from gachicam.domain.model import DrillMode, VerticalDrill, ContourMill
from gachicam.importers.dxf import load_job
from gachicam.planning.ordering import group_by_tool, group_switch_count

ROOT = Path(__file__).resolve().parents[1]


class ToolGroupingTests(unittest.TestCase):
    @staticmethod
    def sample_job():
        job = load_job(ROOT / 'examples' / 'gachicam_example.dxf')
        sample = next(op for op in job.operations if isinstance(op, VerticalDrill))
        # This mirrors the user's real DXF pattern: 10/25/10/25 repeated.
        drills = [replace(sample, diameter=float(10 if i % 2 == 0 else 25),
                          x=30 + i * 3.0, y=60) for i in range(48)]
        mill = next(op for op in job.operations if isinstance(op, ContourMill))
        return replace(job, operations=tuple(drills + [mill]))

    def test_48_alternating_drills_become_2_groups(self):
        job = self.sample_job()
        ordered = group_by_tool(job.operations)
        self.assertEqual(group_switch_count(job.operations), 49)
        self.assertEqual(group_switch_count(ordered), 3)
        self.assertEqual([d.diameter for d in ordered[:48]], [10.0]*24 + [25.0]*24)
        self.assertEqual(Counter(map(id, ordered)), Counter(map(id, job.operations)))
        # Original order is still available as Job.operations in the saved source Job.
        self.assertEqual(group_by_tool(ordered), ordered)

    def test_blind_and_through_same_diameter_do_not_share_a_group(self):
        j = self.sample_job()
        dr = j.operations[0]
        blind = replace(dr, mode=DrillMode.BLIND, depth=8)
        through = replace(dr, mode=DrillMode.THROUGH, depth=None)
        operations = (blind, through, blind, through)
        grouped = group_by_tool(operations)
        self.assertEqual(grouped, (blind, blind, through, through))
        self.assertEqual(group_switch_count(grouped), 2)

    def test_grouped_order_controls_w1_and_w5_and_reuses_w5_cycle(self):
        job = self.sample_job()
        grouped = replace(job, operations=group_by_tool(job.operations))
        with tempfile.TemporaryDirectory() as td:
            outs = generate_job(grouped, td, ['W1', 'W5'])
            w1 = Path(outs['W1']).read_text(encoding='cp1251')
            w5 = Path(outs['W5']).read_text(encoding='utf-8')
            self.assertEqual(w1.count('<102 \\BohrVert\\'), 48)
            self.assertEqual(w5.count('G81 X'), 2)  # one G81 per tool group
            self.assertEqual(w5.count('M13 S8000'), 2)
            self.assertEqual(w5.count('T22\n'), 1)
            self.assertEqual(w5.count('T29\n'), 1)
            self.assertLess(w5.index('T22\n'), w5.index('T29\n'))
            self.assertLess(w5.index('T29\n'), w5.index('// ---- F_'))
            self.assertFalse(any(l.lstrip().startswith(';') for l in w5.splitlines()))
            self.assertEqual(w5.count('\nX'), 46)  # 2 first XY are on G81 lines
            # Regrouping must not change existing Z pass sequences.
            self.assertEqual(next(o for o in grouped.operations if isinstance(o, ContourMill)).passes_z,
                             next(o for o in job.operations if isinstance(o, ContourMill)).passes_z)


if __name__ == '__main__':
    unittest.main()
