"""Optional native PyQt6 editor test, executed on a GUI-equipped machine."""
import os
import unittest
from dataclasses import replace
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt
    from gachicam.ui.main_window import MainWindow
except ImportError:
    QApplication = None

from gachicam.importers.dxf import load_job
from gachicam.domain.model import VerticalDrill
from gachicam.planning.ordering import operation_groups


@unittest.skipUnless(QApplication is not None, 'PyQt6 unavailable in this test environment')
class GroupEditorUiTests(unittest.TestCase):
    def test_move_group_to_top_reorders_job_not_only_list(self):
        app = QApplication.instance() or QApplication([])
        path = (Path(__file__).resolve().parents[1] / 'examples' / 'gachicam_example.dxf').resolve()
        job = load_job(path)
        drill = next(op for op in job.operations if isinstance(op, VerticalDrill))
        varied = (replace(drill, diameter=10.0, x=10),
                  replace(drill, diameter=25.0, x=20),
                  replace(drill, diameter=10.0, x=30),
                  replace(drill, diameter=25.0, x=40))
        job = replace(job, operations=varied)
        window = MainWindow()
        try:
            window.jobs[str(path)] = job
            window.original_operations[str(path)] = job.operations
            window._enqueue([str(path)])
            window.group_current_operations()
            self.assertEqual(window.groups.count(), 2)
            self.assertEqual(window.operation_tabs.currentIndex(), 0)
            window.groups.setCurrentRow(1)
            window.move_group_to_top()
            app.processEvents()  # flush deferred UI refresh after drag/drop
            actual = window.jobs[str(path)].operations
            self.assertEqual([op.diameter for op in actual], [25.0, 25.0, 10.0, 10.0])
            self.assertEqual(window.ops.count(), 4)
        finally:
            window.close()


if __name__ == '__main__':
    unittest.main()
