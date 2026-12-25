import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from gachicam.app import generate_job
from gachicam.domain.model import ContourMill, VerticalDrill
from gachicam.importers.dxf import load_job

ROOT = Path(__file__).resolve().parents[1]


class OperationOrderTests(unittest.TestCase):
    def test_reordered_job_is_respected_by_w1_and_w5(self):
        job = load_job(ROOT / "examples" / "gachicam_example.dxf")
        mill = next(o for o in job.operations if isinstance(o, ContourMill))
        drill = next(o for o in job.operations if isinstance(o, VerticalDrill))
        # Build a minimal execution order: drill first, then mill.
        reordered = replace(job, operations=(drill, mill))
        with tempfile.TemporaryDirectory() as td:
            outs = generate_job(reordered, td, ["W1", "W5"])
            w1 = Path(outs["W1"]).read_text(encoding="cp1251")
            w5 = Path(outs["W5"]).read_text(encoding="utf-8")
            # In W1 contour geometry declarations may precede macros, but the
            # executable drilling macro must precede the milling macro.
            self.assertLess(w1.index("<102 \\BohrVert\\"), w1.index("<105 \\Konturfraesen\\"))
            # W5 is linear G-code; semantic comments make the order explicit.
            self.assertLess(w5.index("// ---- Drill"), w5.index("// ---- F_"))


if __name__ == "__main__":
    unittest.main()
