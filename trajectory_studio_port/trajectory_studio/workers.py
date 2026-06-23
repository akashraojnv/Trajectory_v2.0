import traceback

from PyQt6.QtCore import QObject, pyqtSignal


class TrajectoryWorker(QObject):
    progress = pyqtSignal(float, str)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, config):
        super().__init__()
        self.config = config

    def run(self):
        try:
            from trajectory_studio_port.core.pipeline import run

            result = run(
                self.config,
                progress_cb=lambda fraction, message: self.progress.emit(
                    float(fraction), str(message)
                ),
            )
            self.finished.emit(result)
        except Exception:
            self.failed.emit(traceback.format_exc())


class ConverterWorker(QObject):
    status = pyqtSignal(str)
    log = pyqtSignal(str)
    finished = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, params):
        super().__init__()
        self.params = params

    def run(self):
        try:
            from trajectory_studio_port.hex_to_odometer import run_pipeline

            run_pipeline(
                self.params,
                log=lambda message: self.log.emit(str(message)),
                status=lambda message: self.status.emit(str(message)),
            )
            self.finished.emit()
        except Exception:
            self.failed.emit(traceback.format_exc())


class OverlayLoadWorker(QObject):
    progress = pyqtSignal(str)
    finished = pyqtSignal(str, object)
    failed = pyqtSignal(str)

    def __init__(self, kind, path):
        super().__init__()
        self.kind = kind
        self.path = path

    def run(self):
        try:
            from trajectory_studio_port.overlay_compare import load_latlon

            data = load_latlon(self.path, progress_cb=lambda m: self.progress.emit(str(m)))
            self.finished.emit(self.kind, data)
        except Exception:
            self.failed.emit(traceback.format_exc())
