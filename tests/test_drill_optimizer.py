"""Regression coverage for deterministic nearest-neighbour drilling routes."""
import re
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path

from gachicam.app import generate_job
from gachicam.domain.model import DrillMode, VerticalDrill, ContourMill
from gachicam.importers.dxf import load_job
from gachicam.planning.drill_optimizer import (
    drill_travel_length, group_and_optimize_drills,
    nearest_neighbor_drills, optimize_drill_runs,
)
from gachicam.planning.ordering import operation_group_key, operation_groups, reorder_operation_groups

ROOT = Path(__file__).resolve().parents[1]


class DrillOptimizerTests(unittest.TestCase):
    def samples(self):
        job = load_job(ROOT / 'examples' / 'gachicam_example.dxf')
        d = next(o for o in job.operations if isinstance(o, VerticalDrill))
        m = next(o for o in job.operations if isinstance(o, ContourMill))
        # deliberately awful traversal (500 -> 10 -> 400 -> 20)
        x = (500.0, 10.0, 400.0, 20.0)
        return job, [replace(d, x=v, y=40., diameter=10.,
                             depth=2., mode=DrillMode.BLIND) for v in x], m

    def test_nearest_neighbor_reduces_known_bad_rapid_path(self):
        _, ds, _ = self.samples()
        route = nearest_neighbor_drills(ds, (0., 40.))
        self.assertEqual([d.x for d in route], [10., 20., 400., 500.])
        self.assertLess(drill_travel_length(route, (0.,40.)),
                        drill_travel_length(ds, (0.,40.)))
        self.assertEqual(Counter(map(id, route)), Counter(map(id, ds)))

    def test_manual_group_order_and_milling_barrier_not_crossed(self):
        _, ds, mill = self.samples()
        d25 = [replace(d, x=200+i*30, diameter=25., depth=8.) for i, d in enumerate(ds[:2])]
        ops = tuple(d25 + [mill] + ds)
        optimized = optimize_drill_runs(ops)
        self.assertEqual(optimized[2], mill)
        self.assertTrue(all(o.diameter == 25 for o in optimized[:2]))
        self.assertTrue(all(o.diameter == 10 for o in optimized[3:]))
        self.assertEqual(Counter(map(id, ops)), Counter(map(id, optimized)))
        for old, new in zip(sorted(ops,key=id), sorted(optimized,key=id)):
            self.assertIs(old, new)

    def test_grouping_and_manual_group_reorder_then_local_optimization(self):
        _, ds, _ = self.samples()
        other = [replace(d, diameter=25., x=600. + i, depth=8.) for i,d in enumerate(ds[:2])]
        interleaved = (ds[0],other[0],ds[1],other[1],ds[2],ds[3])
        grouped = group_and_optimize_drills(interleaved)
        self.assertEqual(len(operation_groups(grouped)), 2)
        keys = list(operation_groups(grouped))
        changed = reorder_operation_groups(grouped, list(reversed(keys)))
        next_route = optimize_drill_runs(changed)
        self.assertEqual([operation_group_key(o) for o in next_route],
                         [keys[1]]*2 + [keys[0]]*4)
        self.assertEqual(Counter(map(id, next_route)), Counter(map(id, interleaved)))

    def test_reject_mixed_tool_or_depth(self):
        _, ds, _ = self.samples()
        with self.assertRaises(ValueError):
            nearest_neighbor_drills((ds[0], replace(ds[1], depth=8.)))
        with self.assertRaises(ValueError):
            nearest_neighbor_drills((ds[0], replace(ds[1], diameter=25.)))

    def test_w1_and_w5_emit_optimized_order_without_geom_change(self):
        job, ds, mill = self.samples()
        new_ops = group_and_optimize_drills((ds[0], ds[1], ds[2], ds[3], mill))
        self.assertEqual([o.x for o in new_ops[:4]], [10., 20., 400., 500.])
        generated = replace(job, operations=new_ops)
        with tempfile.TemporaryDirectory() as td:
            outputs = generate_job(generated, td, ('W1', 'W5'))
            w1 = Path(outputs['W1']).read_text(encoding='cp1251')
            w5 = Path(outputs['W5']).read_text(encoding='utf-8')
            # W1 drilling XY stays in canonical orientation.
            xs = [float(v) for v in re.findall(r'XA="([0-9.]+)"', w1)]
            self.assertEqual(xs[:4], [10., 20., 400., 500.])
            # W5 -90deg: machine Y = canonical xmax - X.
            block = w5.split('G81 X',1)[1].split('G80',1)[0]
            ys = [float(y) for y in re.findall(r'Y(-?[0-9.]+)', 'G81 X'+block)]
            self.assertEqual(ys, [290.,280.,-100.,-200.])
            self.assertFalse(any(line.lstrip().startswith(';') for line in w5.splitlines()))
            # Milling output must be unchanged; only drill XY ordering may vary.
            reference_files = generate_job(replace(job, operations=tuple(ds + [mill])),
                                           Path(td) / 'reference', ('W1', 'W5'))
            ref_w5 = Path(reference_files['W5']).read_text(encoding='utf-8')
            self.assertEqual(w5.split('// ---- F_', 1)[1],
                             ref_w5.split('// ---- F_', 1)[1])


if __name__ == '__main__':
    unittest.main()
