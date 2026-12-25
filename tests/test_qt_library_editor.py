"""Optional offscreen smoke test for the actual PyQt library editor."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
try:
    from PyQt6.QtWidgets import QApplication
    from gachicam.ui.library_editor import TechnologyLibraryEditor
except ImportError:
    QApplication=None

from gachicam.app import generate


@unittest.skipUnless(QApplication is not None,'PyQt6 not installed in test environment')
class TechnologyEditorGuiTest(unittest.TestCase):
    def test_edit_save_restart_updates_w5_and_keeps_other_machine(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'GACHICAM_LIBRARY_DIR':td}):
            dialog=TechnologyLibraryEditor()
            try:
                self.assertEqual(dialog.current_mid,'W5')
                dialog.tables['milling'].table.item(0,2).setText('17000')
                dialog.tables['milling'].table.item(0,3).setText('14500')
                dialog.machine.setCurrentText('W1')
                self.assertEqual(dialog.current_mid,'W1')
                dialog.machine.setCurrentText('W5')
                self.assertEqual(dialog.tables['milling'].table.item(0,3).text(),'14500')
                dialog._save()
            finally:
                dialog.close()
            fresh=TechnologyLibraryEditor()
            try:
                self.assertEqual(fresh.tables['milling'].table.item(0,3).text(),'14500')
            finally:
                fresh.close()
            with tempfile.TemporaryDirectory() as out:
                _,outputs=generate(Path(__file__).resolve().parents[1]/'examples/gachicam_example.dxf',out,['W5'])
                nc=outputs['W5'].read_text(encoding='utf-8')
                self.assertIn('M03 S17000',nc)
                self.assertIn(' F14500',nc)
            app.processEvents()
