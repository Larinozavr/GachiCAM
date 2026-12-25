import sys
from PyQt6.QtWidgets import QApplication
from gachicam.ui.main_window import MainWindow

def main():
    app=QApplication(sys.argv); app.setApplicationName("GachiCAM")
    w=MainWindow(); w.show(); return app.exec()

if __name__=="__main__": raise SystemExit(main())
