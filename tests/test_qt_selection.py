"""Qt-native selection/highlight regression tests; run offscreen with PyQt6."""
import os
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt
    from gachicam.ui.main_window import MainWindow, DARK, LIGHT
except ImportError:
    QApplication = None

from gachicam.planning.ordering import operation_groups


@unittest.skipUnless(QApplication is not None, 'PyQt6 unavailable in this environment')
class SelectionHighlightTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.window = MainWindow()
        self.path = (Path(__file__).resolve().parents[1] /
                     'examples' / 'gachicam_example.dxf').resolve()
        self.window._enqueue([str(self.path)])
        self.app.processEvents()

    def tearDown(self):
        self.window.close()

    def test_selected_operation_highlight_survives_w5_rotation_and_theme(self):
        w = self.window
        self.assertGreater(w.ops.count(), 0)
        w.operation_tabs.setCurrentIndex(1)
        w.ops.setCurrentRow(0)
        self.app.processEvents()
        id0 = w.ops.item(0).data(Qt.ItemDataRole.UserRole)
        self.assertEqual(w.view._highlighted_ids, frozenset((id0,)))
        self.assertFalse(w.view._highlight_stroke.path().isEmpty())
        w.preview.setCurrentIndex(4)  # W5 -90°
        self.app.processEvents()
        self.assertEqual(w.view._highlighted_ids, frozenset((id0,)))
        self.assertFalse(w.view._highlight_stroke.path().isEmpty())
        w.theme.setCurrentIndex(1)  # light
        self.app.processEvents()
        self.assertEqual(w.view._highlighted_ids, frozenset((id0,)))
        self.assertFalse(w.view._highlight_stroke.path().isEmpty())

    def test_group_highlights_all_members_and_survives_move(self):
        w = self.window
        w.group_current_operations()
        self.assertGreater(w.groups.count(), 0)
        w.operation_tabs.setCurrentIndex(0)
        w.groups.setCurrentRow(w.groups.count() - 1)
        self.app.processEvents()
        key = w._group_key_from_item(w.groups.currentItem())
        job = w.jobs[str(self.path)]
        expected = frozenset(id(op) for op in operation_groups(job.operations)[key])
        self.assertEqual(w.view._highlighted_ids, expected)
        w.move_group_to_top()
        self.app.processEvents()
        self.assertEqual(w.view._highlighted_ids, expected)
        w.operation_tabs.setCurrentIndex(1)
        w.ops.setCurrentRow(0)
        self.app.processEvents()
        self.assertEqual(len(w.view._highlighted_ids), 1)
        w.ops.setCurrentRow(-1)
        self.app.processEvents()
        self.assertFalse(w.view._highlighted_ids)
        self.assertFalse(w.view._highlight_stroke.isVisible())

    def test_selection_does_not_change_generated_programs(self):
        from gachicam.app import generate_job
        from tempfile import TemporaryDirectory
        w = self.window
        with TemporaryDirectory() as a, TemporaryDirectory() as b:
            src = w.jobs[str(self.path)]
            before = generate_job(src, a, ['W1', 'W5'])
            w.ops.setCurrentRow(0)
            w.preview.setCurrentIndex(4)
            w.theme.setCurrentIndex(1)
            after = generate_job(w.jobs[str(self.path)], b, ['W1', 'W5'])
            for machine in ['W1', 'W5']:
                self.assertEqual(Path(before[machine]).read_bytes(),
                                 Path(after[machine]).read_bytes())


class ThemeStyleTests(unittest.TestCase):
    def test_explicit_button_contrast_and_modern_scrollbars(self):
        from pathlib import Path
        # Static style regression works even in headless environments.
        text = (Path(__file__).resolve().parents[1] / 'gachicam' / 'ui' /
                'main_window.py').read_text(encoding='utf-8')
        self.assertIn('QPushButton[kind="primary"]', text)
        self.assertIn('QScrollBar::handle:vertical:hover', text)
        self.assertIn('QScrollBar::handle:horizontal:hover', text)
        self.assertIn('def highlight_operations', text)

if __name__ == '__main__':
    unittest.main()
