"""One-call optional registration of KDT as an extra dock in GachiCAM's QMainWindow."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDockWidget, QMainWindow
from .qt_panel import KDTWidget

def attach_kdt_dock(window: QMainWindow, job_provider=None):
    """Called from the existing main window's __init__. Does not change W1-W6 logic."""
    if not isinstance(window,QMainWindow):
        raise TypeError('KDT integration requires a QMainWindow host')
    dock=QDockWidget('KDT · XML присадочник',window)
    dock.setObjectName('GachiCAM_KDT_Dock')
    dock.setWidget(KDTWidget(dock, job_provider=job_provider))
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,dock)
    window.kdt_dock=dock
    return dock
