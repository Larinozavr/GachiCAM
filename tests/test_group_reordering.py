"""One drag must move a complete operation group, preserving its children."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from gachicam.app import generate_job
from gachicam.domain.model import DrillMode, VerticalDrill, ContourMill
from gachicam.importers.dxf import load_job
from gachicam.planning.ordering import (
    operation_group_key, operation_groups, group_by_tool,
    reorder_operation_groups, group_switch_count,
)

ROOT = Path(__file__).resolve().parents[1]


class GroupDragTests(unittest.TestCase):
    def build_job(self):
        job = load_job(ROOT / "examples" / "gachicam_example.dxf")
        sample = next(op for op in job.operations if isinstance(op, VerticalDrill))
        mill = next(op for op in job.operations if isinstance(op, ContourMill))
        ops = (
            replace(sample, diameter=10.0, mode=DrillMode.BLIND, depth=2.0, x=10),
            replace(sample, diameter=25.0, mode=DrillMode.BLIND, depth=2.0, x=20),
            replace(sample, diameter=10.0, mode=DrillMode.BLIND, depth=2.0, x=30),
            replace(sample, diameter=25.0, mode=DrillMode.BLIND, depth=8.0, x=40),
            replace(sample, diameter=25.0, mode=DrillMode.BLIND, depth=2.0, x=50),
            mill,
        )
        return replace(job, operations=ops)

    def test_separate_depths_and_move_entire_group_first(self):
        job = self.build_job()
        groups = operation_groups(job.operations)
        self.assertEqual(len(groups), 4)
        self.assertEqual([len(members) for members in groups.values()], [2, 2, 1, 1])
        keys = list(groups)
        desired = [keys[1], keys[0], keys[2], keys[3]]
        reordered = reorder_operation_groups(job.operations, desired)
        self.assertEqual(len(reordered), len(job.operations))
        self.assertEqual([op.x for op in reordered if isinstance(op, VerticalDrill)],
                         [20, 50, 10, 30, 40])
        self.assertEqual([operation_group_key(op) for op in reordered[:2]], [keys[1]]*2)
        self.assertEqual(reordered[2].depth, 2.0)
        self.assertEqual(reordered[4].depth, 8.0)
        self.assertEqual(group_switch_count(reordered), 4)

    def test_invalid_group_permutation_is_rejected(self):
        keys = list(operation_groups(self.build_job().operations))
        for invalid in (keys[:-1], keys + [keys[0]], [keys[0]] * len(keys)):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    reorder_operation_groups(self.build_job().operations, invalid)

    def test_group_order_reaches_both_postprocessors(self):
        job = self.build_job()
        keys = list(operation_groups(job.operations))
        ordered = reorder_operation_groups(job.operations,
                                           [keys[1], keys[0], keys[2], keys[3]])
        with tempfile.TemporaryDirectory() as temp:
            files = generate_job(replace(job, operations=ordered), temp, ("W1", "W5"))
            w1 = Path(files['W1']).read_text(encoding='cp1251')
            w5 = Path(files['W5']).read_text(encoding='utf-8')
            # Ø25 must be machined before Ø10, on *both* controllers.
            self.assertLess(w5.index('T29\n'), w5.index('T22\n'))
            self.assertLess(w1.index('DU="25'), w1.index('DU="10'))
            # The two Ø25/2 mm holes remain adjacent in the same W5 cycle.
            self.assertLess(w5.index('T29\n'), w5.index('T22\n'))
            self.assertTrue(all(not line.lstrip().startswith(';') for line in w5.splitlines()))


if __name__ == '__main__':
    unittest.main()
