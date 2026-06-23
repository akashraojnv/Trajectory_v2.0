import os
import sys

os.environ.setdefault("QT_API", "pyqt6")

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QApplication

from trajectory_studio_port.trajectory_studio.app import MainWindow
from trajectory_studio_port.trajectory_studio.theme import PALETTE, stylesheet


APP_NAME = "IPIG Navigation & Trajectory Studio"


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Trajectory Utility")
    try:
        import pyqtgraph as pg

        pg.setConfigOptions(antialias=True, foreground=PALETTE["ink"])
    except Exception:
        pass
    app.setStyleSheet(stylesheet())
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
