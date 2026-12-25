"""Optional offscreen Qt coverage; skipped only when PyQt6 is unavailable."""
import os
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import QPointF
    from gachicam.ui.main_window import CamView
except ImportError:
    QApplication = None

from gachicam.importers.dxf import load_job


@unittest.skipUnless(QApplication is not None, 'PyQt6 not installed in test environment')
class QtHoverTests(unittest.TestCase):
    def test_hover_circle_center_and_outer_edge_show_tooltips(self):
        app = QApplication.instance() or QApplication([])
        view = CamView()
        view.resize(850, 550)
        view.show()
        app.processEvents()
        job = load_job(Path(__file__).resolve().parents[1] / 'examples' / 'gachicam_example.dxf')
        view.draw_job(job)
        app.processEvents()
        from gachicam.domain.model import VerticalDrill
        drill = next(op for op in job.operations if isinstance(op, VerticalDrill))
        pos = view.mapFromScene(QPointF(drill.x, -drill.y))
        tooltip = view.tooltip_at_viewport(QPointF(pos))
        self.assertIsNotNone(tooltip)
        self.assertIn('DRILL', tooltip)
        self.assertIn('Ø5', tooltip)
        view.close()


if __name__ == '__main__':
    unittest.main()
