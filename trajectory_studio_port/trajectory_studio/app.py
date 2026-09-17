import glob
import json
import os
import sys

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PyQt6.QtCore import QObject, QThread, Qt, QUrl, pyqtSlot
from PyQt6.QtGui import QAction, QPainter, QPageSize, QPdfWriter
from PyQt6.QtSvg import QSvgGenerator
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from trajectory_studio_port.core import io_loaders as io
from trajectory_studio_port.core.pipeline import Config
from trajectory_studio_port.hex_to_odometer import parse_triplet
from trajectory_studio_port.overlay_3d_map import placeholder_3d_html, render_3d_overlay_map
from trajectory_studio_port.overlay_compare import _polyline_length, cross_track, to_shared_ned
from trajectory_studio_port.overlay_map import (
    MAP_AVAILABLE,
    configure_web_view,
    missing_map_dependency_text,
    placeholder_html,
    render_overlay_map,
)
from trajectory_studio_port.trajectory_studio.theme import PALETTE
from trajectory_studio_port.trajectory_studio.widgets import (
    _label,
    fade_in,
    metric,
    panel,
    path_row,
    section_heading,
    set_status_dot,
    status_dot,
)
from trajectory_studio_port.trajectory_studio.workers import (
    ConverterWorker,
    OverlayLoadWorker,
    TrajectoryWorker,
)

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None

try:
    from PyQt6.QtWebChannel import QWebChannel
except ImportError:
    QWebChannel = None


class MapSelectionBridge(QObject):
    def __init__(self, overlay_page):
        super().__init__(overlay_page)
        self.overlay_page = overlay_page

    @pyqtSlot(str)
    def selectAltitudeRange(self, payload):
        self.overlay_page._on_map3d_selection_payload(payload)

def _configure_plot(plot, title="", x_label="", y_label=""):
    plot.setBackground(PALETTE["surface"])
    plot.showGrid(x=True, y=True, alpha=0.16)
    plot.setTitle(title, color=PALETTE["ink"], size="11pt")
    plot.setLabel("bottom", x_label, color=PALETTE["muted"])
    plot.setLabel("left", y_label, color=PALETTE["muted"])
    for axis_name in ("bottom", "left"):
        axis = plot.getAxis(axis_name)
        axis.setPen(PALETTE["line"])
        axis.setTextPen(PALETTE["muted"])


class ExportDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export trajectory")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.addLayout(
            section_heading(
                "Coordinate format",
                "The exported path uses the reconstructed rows currently held by the app.",
            )
        )
        self.combo = QComboBox()
        self.combo.addItem("Latitude / Longitude", "latlong")
        self.combo.addItem("North / East (NED)", "ned")
        self.combo.addItem("Both coordinate systems", "both")
        layout.addWidget(self.combo)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def mode(self):
        return self.combo.currentData()


class TrajectoryPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.detection = {"imu": None, "odometers": [], "markers": None}
        self.result = None
        self.thread = None
        self.worker = None
        self.wheel_rows = []
        self._build()
        self._rebuild_wheel_rows()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(16)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Trajectory reconstruction")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Turn synchronized sensor runs into an anchored horizontal path.")
        subtitle.setObjectName("PageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        self.reset_button = QPushButton("Reset views")
        self.reset_button.setToolTip("Fit the trajectory and attitude plots to their full data extents.")
        self.reset_button.clicked.connect(self.reset_plot_views)
        self.att_export = QPushButton("Export attitude")
        self.att_export.setEnabled(False)
        self.att_export.clicked.connect(self.export_attitude)
        self.traj_export = QPushButton("Export trajectory")
        self.traj_export.setObjectName("AccentButton")
        self.traj_export.setEnabled(False)
        self.traj_export.clicked.connect(self.export_trajectory)
        header.addWidget(self.reset_button)
        header.addWidget(self.att_export)
        header.addWidget(self.traj_export)
        root.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_controls())
        splitter.addWidget(self._build_workspace())
        splitter.setSizes([390, 850])
        root.addWidget(splitter, 1)

    def _build_controls(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setMinimumWidth(350)
        scroll.setMaximumWidth(470)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.setSpacing(12)

        p1 = panel()
        p1.layout().addLayout(section_heading("1 - Input run", "Choose a folder containing one IMU CSV, one or more odometers, and marker fixes."))
        row = QHBoxLayout()
        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)
        self.folder_edit.setPlaceholderText("No input folder selected")
        pick = QPushButton("Select folder")
        pick.setObjectName("PrimaryButton")
        pick.clicked.connect(self.select_folder)
        row.addWidget(self.folder_edit, 1)
        row.addWidget(pick)
        p1.layout().addLayout(row)
        self.imu_status = status_dot("IMU not detected")
        self.odo_status = status_dot("Odometers not detected")
        self.marker_status = status_dot("Markers not detected")
        for w in (self.imu_status, self.odo_status, self.marker_status):
            p1.layout().addWidget(w)
        layout.addWidget(p1)

        p2 = panel()
        p2.layout().addLayout(section_heading("2 - Run configuration", "Defaults suit the current processing pipeline and can be adjusted per run."))
        form = QFormLayout()
        form.setSpacing(9)
        self.latitude = QDoubleSpinBox()
        self.latitude.setRange(-90, 90)
        self.latitude.setDecimals(7)
        self.latitude.setSpecialValueText("Auto")
        self.latitude.setValue(-90)
        self.forward_axis = QComboBox()
        self.forward_axis.addItems(["auto", "+X", "+Y", "-X", "-Y"])
        self.forward_axis.setItemText(0, "Auto (from IMU)")
        self.leveling_tau = QDoubleSpinBox()
        self.leveling_tau.setRange(10, 10000)
        self.leveling_tau.setDecimals(0)
        self.leveling_tau.setValue(600)
        self.leveling_tau.setSuffix(" s")
        self.output_spacing = QDoubleSpinBox()
        self.output_spacing.setRange(0.01, 100)
        self.output_spacing.setDecimals(2)
        self.output_spacing.setValue(1.0)
        self.output_spacing.setSuffix(" m")
        self.output_spacing_all_rows = QCheckBox("Use every INS row")
        self.output_spacing_all_rows.setToolTip("Disable distance resampling and emit one row for every available INS sample inside the marker window.")
        self.output_spacing_all_rows.toggled.connect(self.output_spacing.setDisabled)
        spacing_host = QWidget()
        spacing_layout = QHBoxLayout(spacing_host)
        spacing_layout.setContentsMargins(0, 0, 0, 0)
        spacing_layout.setSpacing(10)
        spacing_layout.addWidget(self.output_spacing)
        spacing_layout.addWidget(self.output_spacing_all_rows)
        spacing_layout.addStretch()
        self.heading_plan = QComboBox()
        self.heading_plan.addItem("Marker-smoothed (recommended)", "marker-smooth")
        self.heading_plan.addItem("Raw gyro + segment anchoring", "none")
        self.refine = QCheckBox("Refine heading with continuity smoother")
        self.refine.setToolTip("Uses SciPy for a smoother marker-to-marker heading correction.")
        self.refine.setChecked(True)
        self.refine.toggled.connect(lambda checked: self.heading_plan.setCurrentIndex(0 if checked else 1))
        self.heading_plan.currentIndexChanged.connect(lambda: self.refine.setChecked(self.heading_plan.currentData() == "marker-smooth"))
        form.addRow("Launcher latitude", self.latitude)
        form.addRow("IMU forward axis", self.forward_axis)
        form.addRow("Leveling time constant", self.leveling_tau)
        form.addRow("Output spacing", spacing_host)
        form.addRow("Heading plan", self.heading_plan)
        form.addRow("", self.refine)
        p2.layout().addLayout(form)
        layout.addWidget(p2)

        p3 = panel()
        p3.layout().addLayout(section_heading("3 - Wheel calibration", "Set the number of wheels, then calibrate each wheel independently."))
        count_row = QHBoxLayout()
        count_row.addWidget(QLabel("Number of wheels"))
        self.wheel_count = QSpinBox()
        self.wheel_count.setRange(1, 32)
        self.wheel_count.setValue(1)
        self.wheel_count.setToolTip("This must match the number of odometer files detected in the input folder.")
        self.wheel_count.valueChanged.connect(self._rebuild_wheel_rows)
        count_row.addWidget(self.wheel_count)
        count_row.addStretch()
        p3.layout().addLayout(count_row)
        header_grid = QGridLayout()
        header_grid.setContentsMargins(4, 0, 15, 0)
        header_grid.setHorizontalSpacing(6)
        for i, (txt, width) in enumerate([("Wheel / odometer", 112), ("Diameter (mm)", 96), ("Counts / rev", 96)]):
            lab = QLabel(txt)
            lab.setStyleSheet("color: #172230; background: transparent; font-size: 9pt; font-weight: 700;")
            if i == 0:
                lab.setMinimumWidth(width)
                lab.setMaximumWidth(145)
            else:
                lab.setFixedWidth(width)
            header_grid.addWidget(lab, 0, i)
        p3.layout().addLayout(header_grid)
        self.wheel_scroll = QScrollArea()
        self.wheel_scroll.setObjectName("WheelRowsScroll")
        self.wheel_scroll.setWidgetResizable(True)
        self.wheel_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.wheel_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.wheel_scroll.setMinimumHeight(155)
        self.wheel_scroll.setMaximumHeight(290)
        self.wheel_host = QWidget()
        self.wheel_host.setObjectName("WheelRowsHost")
        self.wheel_host.setAutoFillBackground(True)
        self.wheel_grid = QGridLayout(self.wheel_host)
        self.wheel_grid.setSizeConstraint(QGridLayout.SizeConstraint.SetMinAndMaxSize)
        self.wheel_grid.setContentsMargins(4, 4, 4, 4)
        self.wheel_grid.setHorizontalSpacing(6)
        self.wheel_grid.setVerticalSpacing(7)
        self.wheel_scroll.setWidget(self.wheel_host)
        p3.layout().addWidget(self.wheel_scroll)
        self.wheel_hint = _label("Select an input folder to detect odometers.", muted=True, wrap=True)
        p3.layout().addWidget(self.wheel_hint)
        layout.addWidget(p3)

        p4 = panel()
        self.run_button = QPushButton("Run reconstruction")
        self.run_button.setObjectName("PrimaryButton")
        self.run_button.clicked.connect(self.run_reconstruction)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress_label = _label("Ready", muted=True, wrap=True)
        p4.layout().addWidget(self.run_button)
        p4.layout().addWidget(self.progress)
        p4.layout().addWidget(self.progress_label)
        layout.addWidget(p4)
        layout.addStretch()
        scroll.setWidget(host)
        return scroll

    def _build_workspace(self):
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        metrics_layout = QHBoxLayout()
        self.metrics_panel = panel(metrics_layout)
        self.length_metric = metric("Path length")
        self.markers_metric = metric("Markers")
        self.method_metric = metric("Method")
        self.scale_metric = metric("Median scale")
        for w in (self.length_metric, self.markers_metric, self.method_metric, self.scale_metric):
            metrics_layout.addWidget(w)
        metrics_layout.addStretch()
        layout.addWidget(self.metrics_panel)

        tabs = QTabWidget()
        chart_panel = panel()
        self.trajectory_plot = pg.PlotWidget()
        _configure_plot(self.trajectory_plot, "Horizontal NED trajectory", "East (m)", "North (m)")
        self.trajectory_plot.setAspectLocked(True)
        self.trajectory_plot.setMenuEnabled(True)
        self.trajectory_plot.addLegend(offset=(14, 14))
        chart_panel.layout().addWidget(self.trajectory_plot)
        tabs.addTab(chart_panel, "NED plan")
        geo_panel = panel()
        self.geo_plot = pg.PlotWidget()
        _configure_plot(self.geo_plot, "Geodetic trajectory", "Longitude", "Latitude")
        self.geo_plot.setMenuEnabled(True)
        self.geo_plot.addLegend(offset=(14, 14))
        geo_panel.layout().addWidget(self.geo_plot)
        tabs.addTab(geo_panel, "Latitude / Longitude")
        altitude_panel = panel()
        self.altitude_plot = pg.PlotWidget()
        _configure_plot(self.altitude_plot, "Altitude profile", "Along-track distance (km)", "Altitude (m)")
        self.altitude_plot.setMenuEnabled(True)
        self.altitude_plot.addLegend(offset=(14, 14))
        altitude_panel.layout().addWidget(self.altitude_plot)
        tabs.addTab(altitude_panel, "Altitude")
        attitude_host = QWidget()
        attitude_layout = QVBoxLayout(attitude_host)
        attitude_layout.setContentsMargins(0, 8, 0, 0)
        self.attitude_plot = pg.PlotWidget()
        _configure_plot(self.attitude_plot, "Attitude profile", "Time (s)", "Angle (degrees)")
        self.attitude_plot.addLegend(offset=(14, 14))
        attitude_layout.addWidget(self.attitude_plot)
        tabs.addTab(attitude_host, "Attitude")
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setPlaceholderText("Alignment, origin, wheel-scale, and processing diagnostics will appear here.")
        tabs.addTab(self.diagnostics, "Diagnostics")
        layout.addWidget(panel(QVBoxLayout()))
        layout.itemAt(layout.count() - 1).widget().layout().addWidget(tabs)
        return root

    def _rebuild_wheel_rows(self):
        saved = [(d.value(), c.value()) for _, d, c in getattr(self, "wheel_rows", [])]
        for i in reversed(range(self.wheel_grid.count())):
            item = self.wheel_grid.takeAt(i)
            if item.widget():
                item.widget().deleteLater()
        self.wheel_rows = []
        odos = self.detection.get("odometers") or []
        for row in range(self.wheel_count.value()):
            name = os.path.basename(odos[row]) if row < len(odos) else f"Wheel {row + 1}"
            label = QLabel(name)
            label.setToolTip(name)
            label.setMinimumWidth(112)
            label.setMaximumWidth(145)
            label.setStyleSheet("color: #172230; font-weight: 600;")
            dia = QDoubleSpinBox()
            dia.setRange(0.01, 5000.0)
            dia.setDecimals(3)
            dia.setFixedWidth(96)
            dia.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            dia.setValue(saved[row][0] if row < len(saved) else 126.6)
            dia.setToolTip("Wheel diameter in millimetres")
            counts = QDoubleSpinBox()
            counts.setRange(0.0, 1000000.0)
            counts.setDecimals(3)
            counts.setSpecialValueText("Auto")
            counts.setFixedWidth(96)
            counts.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            counts.setValue(saved[row][1] if row < len(saved) else 0.0)
            counts.setToolTip("Odometer counts per full wheel revolution. Use Auto to match reconstruct_trajectory.py auto selection.")
            self.wheel_grid.addWidget(label, row, 0)
            self.wheel_grid.addWidget(dia, row, 1)
            self.wheel_grid.addWidget(counts, row, 2)
            self.wheel_rows.append((label, dia, counts))
        for col in range(3):
            self.wheel_grid.setColumnStretch(col, 0)
        self.wheel_grid.setRowStretch(self.wheel_count.value(), 1)

    def select_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Select trajectory input folder")
        if not path:
            return
        self.folder_edit.setText(path)
        self.detection = io.autodetect(path)
        self._show_detection()
        self._populate_wheels()
        if self.detection.get("markers"):
            try:
                markers = io.load_markers_latlon(self.detection["markers"])
                self.latitude.setValue(float(markers["lat"].iloc[0]) if hasattr(markers["lat"], "iloc") else float(markers["lat"][0]))
            except Exception as exc:
                QMessageBox.warning(self, "Marker validation", str(exc))

    def _show_detection(self):
        set_status_dot(self.imu_status, "IMU", self.detection.get("imu"))
        set_status_dot(self.odo_status, "Odometers", self.detection.get("odometers"))
        set_status_dot(self.marker_status, "Markers", self.detection.get("markers"))

    def _populate_wheels(self):
        odos = self.detection.get("odometers") or []
        if not odos:
            self.wheel_hint.setText("No odometers detected in the selected folder.")
            self.wheel_hint.setStyleSheet(f"color: {PALETTE['red']};")
            return
        self.wheel_count.setValue(len(odos))
        self._rebuild_wheel_rows()
        self.wheel_hint.setText(f"{len(odos)} odometer(s) detected: {', '.join(os.path.basename(x) for x in odos)}")
        self.wheel_hint.setStyleSheet(f"color: {PALETTE['muted']};")

    def run_reconstruction(self):
        missing = []
        if not self.detection.get("imu"):
            missing.append("IMU")
        if not self.detection.get("odometers"):
            missing.append("odometers")
        if not self.detection.get("markers"):
            missing.append("markers")
        if missing:
            QMessageBox.warning(self, "Missing input data", f"Required files not found: {', '.join(missing)}")
            return
        detected = len(self.detection["odometers"])
        configured = self.wheel_count.value()
        if detected != configured:
            QMessageBox.warning(
                self,
                "Wheel count mismatch",
                f"{detected} odometer file(s) were detected, but {configured} wheel row(s) are configured. Set the wheel count to match the detected odometers.",
            )
            return
        latitude = None if self.latitude.value() == self.latitude.minimum() else self.latitude.value()
        config = Config(
            imu_path=self.detection["imu"],
            odometer_paths=self.detection["odometers"],
            markers_path=self.detection["markers"],
            wheel_diameters_m=[row[1].value() / 1000.0 for row in self.wheel_rows],
            counts_per_rev=[row[2].value() for row in self.wheel_rows],
            latitude_deg=latitude,
            forward_axis="auto" if self.forward_axis.currentIndex() == 0 else self.forward_axis.currentText(),
            refine_heading=self.refine.isChecked(),
            leveling_tau=self.leveling_tau.value(),
            output_spacing_m=None if self.output_spacing_all_rows.isChecked() else self.output_spacing.value(),
            heading_refinement=self.heading_plan.currentData(),
            output_dir=os.path.join(self.folder_edit.text().strip(), "trajectory_output"),
        )
        self._set_running(True)
        self.progress.setValue(0)
        self.progress_label.setText("Preparing reconstruction...")
        self.thread = QThread(self)
        self.worker = TrajectoryWorker(config)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished.connect(self._on_result)
        self.worker.failed.connect(self._on_failure)
        self.worker.finished.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def _set_running(self, running):
        self.run_button.setEnabled(not running)
        self.folder_edit.setEnabled(not running)
        self.wheel_count.setEnabled(not running)
        self.wheel_scroll.setEnabled(not running)
        self.output_spacing_all_rows.setEnabled(not running)
        self.output_spacing.setEnabled((not running) and (not self.output_spacing_all_rows.isChecked()))
        self.run_button.setText("Reconstructing..." if running else "Run reconstruction")

    def _on_progress(self, fraction, message):
        self.progress.setValue(max(0, min(int(fraction * 1000), 1000)))
        self.progress_label.setText(message)
        self.window.statusBar().showMessage(message)

    def _on_result(self, result):
        self.result = result
        self._set_running(False)
        self.progress.setValue(1000)
        self.progress_label.setText("Reconstruction complete")
        self.traj_export.setEnabled(True)
        self.att_export.setEnabled(bool(result.get("attitude")))
        self._render_result()
        self.window.statusBar().showMessage("Reconstruction complete", 5000)
        fade_in(self.metrics_panel, enabled=self.window.motion_enabled)

    def _on_failure(self, details):
        self._set_running(False)
        self.progress.setValue(0)
        self.progress_label.setText("Reconstruction failed")
        self.window.statusBar().showMessage("Reconstruction failed", 5000)
        QMessageBox.critical(self, "Reconstruction failed", details)

    def _render_result(self):
        r = self.result
        t = r["trajectory"]
        m = r["markers"]
        d = r["diagnostics"]
        self.trajectory_plot.clear()
        self.trajectory_plot.addLegend(offset=(14, 14))
        step = max(1, len(t["N"]) // 12000)
        self.trajectory_plot.plot(t["E"][::step], t["N"][::step], pen=pg.mkPen(PALETTE["navy"], width=2), name="Reconstructed path")
        scatter = pg.ScatterPlotItem(
            x=m["E"],
            y=m["N"],
            symbol="t1",
            size=11,
            brush=PALETTE["amber"],
            pen=pg.mkPen(PALETTE["surface"], width=1),
            name="Magnetic markers",
        )
        self.trajectory_plot.addItem(scatter)
        self.trajectory_plot.enableAutoRange()
        self.geo_plot.enableAutoRange()
        self.altitude_plot.enableAutoRange()
        self.attitude_plot.clear()
        self.attitude_plot.addLegend(offset=(14, 14))
        att = r.get("attitude")
        if att:
            att_step = max(1, len(att["t"]) // 14000)
            x = att["t"][::att_step]
            for key, color, label in (
                ("roll", PALETTE["blue"], "Roll"),
                ("pitch", PALETTE["green"], "Pitch"),
                ("yaw", PALETTE["amber"], "Relative yaw"),
            ):
                self.attitude_plot.plot(x, np.degrees(att[key][::att_step]), pen=pg.mkPen(color, width=1.4), name=label)
        self.geo_plot.clear()
        self.geo_plot.addLegend(offset=(14, 14))
        mean_lat = float(np.nanmean(t["lat"]))
        self.geo_plot.setAspectLocked(True, ratio=1 / max(np.cos(np.radians(mean_lat)), 0.1))
        self.geo_plot.plot(t["lon"][::step], t["lat"][::step], pen=pg.mkPen(PALETTE["blue"], width=1.2), name="Reconstructed")
        self.geo_plot.addItem(
            pg.ScatterPlotItem(
                x=[t["lon"][0]],
                y=[t["lat"][0]],
                symbol="o",
                size=11,
                brush=PALETTE["green"],
                pen=pg.mkPen(PALETTE["surface"], width=1),
                name="Launcher",
            )
        )
        self.geo_plot.enableAutoRange()
        self.altitude_plot.clear()
        self.altitude_plot.addLegend(offset=(14, 14))
        distance_km = np.r_[0, np.cumsum(np.hypot(np.diff(t["N"]), np.diff(t["E"])))] / 1000.0
        if "alt" in t:
            self.altitude_plot.plot(distance_km, t["alt"], pen=pg.mkPen(PALETTE["blue"], width=1.4), name="Reconstructed")
        self.altitude_plot.enableAutoRange()
        self.length_metric.value_label.setText(f"{d['length_m'] / 1000:.2f} km")
        self.markers_metric.value_label.setText(str(d["n_markers"]))
        self.method_metric.value_label.setText("Smoother" if d.get("method") == "smoother" else "Rigid")
        self.scale_metric.value_label.setText(f"{d['scale_med']:.4f}")
        bias = ", ".join(f"{v:.3f}" for v in d.get("gyro_bias_dph", []))
        spacing_value = d.get("output_spacing_m")
        spacing_text = "every INS row" if spacing_value is None else f"{spacing_value:.2f} m"
        self.diagnostics.setPlainText(
            "ALIGNMENT\n"
            f"Status             estimated\n"
            f"Window             {d['align_window'][0]:.1f} - {d['align_window'][1]:.1f} s\n"
            f"Roll / pitch       {d['roll_deg']:.3f} deg / {d['pitch_deg']:.3f} deg\n"
            f"Gyro bias          [{bias}] deg/hour\n"
            f"Note               {d.get('align_note') or 'No alignment warnings.'}\n\n"
            "RECONSTRUCTION\n"
            f"Method             {d.get('method') or 'rigid'}\n"
            f"Path length        {d['length_m'] / 1000:.3f} km\n"
            f"Output rows        {d.get('output_rows', len(t['N'])):,}\n"
            f"Output spacing     {spacing_text}\n"
            f"IMU forward axis   {d['forward_axis']} ({d['travel_axis_body']})\n"
            f"Earth-rate lat     {d['earth_rate_latitude_deg']:.7f} deg\n"
            f"Marker count       {d['n_markers']}\n"
            f"Scale min / med / max  {d['scale_min']:.4f} / {d['scale_med']:.4f} / {d['scale_max']:.4f}\n\n"
            "ORIGIN\n"
            f"Latitude           {d['lat0']:.7f}\n"
            f"Longitude          {d['lon0']:.7f}\n"
        )

    def reset_plot_views(self):
        self.trajectory_plot.enableAutoRange()
        self.geo_plot.enableAutoRange()
        self.altitude_plot.enableAutoRange()
        self.attitude_plot.enableAutoRange()
        self.window.statusBar().showMessage("Plot views reset", 3000)

    def export_trajectory(self):
        if not self.result:
            return
        dialog = ExportDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save trajectory CSV", "trajectory.csv", "CSV files (*.csv)")
        if not path:
            return
        t = self.result["trajectory"]
        north, east = np.asarray(t["N"]), np.asarray(t["E"])
        idx = np.arange(len(north))
        data = {"Time_s": np.asarray(t["t"])[idx]}
        mode = dialog.mode()
        if mode in ("latlong", "both"):
            data["Latitude"] = np.asarray(t["lat"])[idx]
            data["Longitude"] = np.asarray(t["lon"])[idx]
            if "alt" in t:
                data["Altitude_m"] = np.asarray(t["alt"])[idx]
        if mode in ("ned", "both"):
            data["North_m"] = north[idx]
            data["East_m"] = east[idx]
            if mode == "ned" and "alt" in t:
                data["Altitude_m"] = np.asarray(t["alt"])[idx]
            if "Down" in t:
                data["Down_m"] = np.asarray(t["Down"])[idx]
        pd.DataFrame(data).to_csv(path, index=False)
        self.window.statusBar().showMessage(f"Saved {len(idx):,} points", 5000)

    def export_attitude(self):
        if not self.result or not self.result.get("attitude"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save attitude CSV", "attitude.csv", "CSV files (*.csv)")
        if not path:
            return
        a = self.result["attitude"]
        t = np.asarray(a["t"])
        idx = np.unique(np.searchsorted(t, np.arange(t[0], t[-1], 1.0)))
        idx = idx[idx < len(t)]
        if not len(idx):
            idx = np.arange(len(t))
        pd.DataFrame(
            {
                "Time_s": t[idx],
                "roll_deg": np.degrees(a["roll"][idx]),
                "pitch_deg": np.degrees(a["pitch"][idx]),
                "relative_yaw_deg": np.degrees(a["yaw"][idx]) % 360.0,
            }
        ).to_csv(path, index=False)
        self.window.statusBar().showMessage(f"Saved {len(idx):,} attitude rows", 5000)


class ConverterPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.thread = None
        self.worker = None
        self.output_dir = None
        self._build()
        self._sync_enabled()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(16)
        title = QLabel("Data preparation")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Build trajectory-ready CSV inputs from field exports and raw files.")
        subtitle.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(subtitle)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._form())
        splitter.addWidget(self._log_panel())
        splitter.setSizes([590, 620])
        root.addWidget(splitter, 1)

    def _form(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.setSpacing(12)
        p1 = panel()
        p1.layout().addLayout(section_heading("Outputs to build", "Select only the source types available for this run."))
        self.odo_check = QCheckBox("Odometer CSVs from ODO HEX files")
        self.mm_check = QCheckBox("Magnetic markers from an Excel workbook")
        self.ins_check = QCheckBox("INS CSV from an exported CSV or INLB HEX")
        for cb in (self.odo_check, self.mm_check, self.ins_check):
            cb.setChecked(True)
            cb.toggled.connect(self._sync_enabled)
            p1.layout().addWidget(cb)
        layout.addWidget(p1)
        p2 = panel()
        p2.layout().addLayout(section_heading("Source files"))
        row, self.odo_dir = path_row("ODO HEX folder", "Folder containing ODO_*.hex", self._pick_directory)
        p2.layout().addLayout(row)
        row, self.marker_file = path_row("Marker workbook", "MM list workbook (.xlsx)", self._pick_excel)
        p2.layout().addLayout(row)
        row, self.ins_file = path_row("INS source", "ins_data.csv or INLB .hex", self._pick_ins)
        p2.layout().addLayout(row)
        row, self.out_dir = path_row("Output folder", "Folder for generated CSV files", self._pick_directory)
        p2.layout().addLayout(row)
        layout.addWidget(p2)
        cal_layout = QVBoxLayout()
        self.calibration_panel = panel(cal_layout)
        cal_layout.addLayout(section_heading("Odometer calibration", "Use a single diameter for all wheels or enter three comma-separated values."))
        form = QFormLayout()
        self.diameter_edit = QLineEdit("126.6")
        self.diameter_edit.setPlaceholderText("126.6 or 126.6, 126.6, 126.6")
        self.magnets_edit = QLineEdit("8, 8, 8")
        self.sample_rate = QDoubleSpinBox()
        self.sample_rate.setRange(1, 100000)
        self.sample_rate.setDecimals(2)
        self.sample_rate.setValue(2000)
        self.sample_rate.setSuffix(" Hz")
        form.addRow("Wheel diameter", self.diameter_edit)
        form.addRow("Magnets per wheel", self.magnets_edit)
        form.addRow("Sample rate", self.sample_rate)
        cal_layout.addLayout(form)
        layout.addWidget(self.calibration_panel)
        p4 = panel()
        row = QHBoxLayout()
        self.build_button = QPushButton("Build input dataset")
        self.build_button.setObjectName("PrimaryButton")
        self.build_button.clicked.connect(self.run_conversion)
        self.open_button = QPushButton("Open output folder")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self.open_output)
        row.addWidget(self.build_button)
        row.addWidget(self.open_button)
        row.addStretch()
        self.status_label = _label("Ready", muted=True, wrap=True)
        p4.layout().addLayout(row)
        p4.layout().addWidget(self.status_label)
        layout.addWidget(p4)
        layout.addStretch()
        scroll.setWidget(host)
        return scroll

    def _log_panel(self):
        p = panel()
        p.layout().addLayout(section_heading("Processing log", "Conversion details and generated filenames are recorded here."))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("The conversion log will appear here.")
        p.layout().addWidget(self.log, 1)
        return p

    def _pick_directory(self, edit):
        path = QFileDialog.getExistingDirectory(self, "Select folder")
        if not path:
            return
        edit.setText(path)
        if edit is self.odo_dir and not self.out_dir.text().strip():
            self.out_dir.setText(os.path.join(os.path.dirname(path.rstrip("/\\")) or path, "app_input"))
            cands = glob.glob(os.path.join(path, "*[mM][mM]*.xls*"))
            if cands and not self.marker_file.text().strip():
                self.marker_file.setText(cands[0])

    def _pick_excel(self, edit):
        path, _ = QFileDialog.getOpenFileName(self, "Select marker workbook", "", "Excel workbooks (*.xlsx *.xls)")
        if path:
            edit.setText(path)

    def _pick_ins(self, edit):
        path, _ = QFileDialog.getOpenFileName(self, "Select INS source", "", "INS source (*.csv *.hex);;All files (*)")
        if path:
            edit.setText(path)

    def _sync_enabled(self):
        self.odo_dir.setEnabled(self.odo_check.isChecked())
        self.marker_file.setEnabled(self.mm_check.isChecked())
        self.ins_file.setEnabled(self.ins_check.isChecked())
        self.calibration_panel.setEnabled(self.odo_check.isChecked())

    def run_conversion(self):
        steps = []
        if self.odo_check.isChecked():
            steps.append("odo")
        if self.mm_check.isChecked():
            steps.append("mm")
        if self.ins_check.isChecked():
            steps.append("ins")
        if not steps:
            QMessageBox.warning(self, "Nothing selected", "Select at least one output to build.")
            return
        if not self.out_dir.text().strip():
            QMessageBox.warning(self, "Output folder", "Choose an output folder.")
            return
        params = {
            "steps": steps,
            "out_dir": self.out_dir.text().strip(),
            "rate": self.sample_rate.value(),
            "odo_dir": self.odo_dir.text().strip(),
            "mm_xlsx": self.marker_file.text().strip() or None,
            "ins_csv": None,
            "inlb_hex": None,
        }
        if "odo" in steps:
            try:
                params["diameters_m"] = [v / 1000.0 for v in parse_triplet(self.diameter_edit.text(), "Wheel diameter")]
                params["magnets"] = parse_triplet(self.magnets_edit.text(), "Magnets per wheel")
            except Exception as exc:
                QMessageBox.warning(self, "Invalid calibration", str(exc))
                return
        if "ins" in steps:
            src = self.ins_file.text().strip()
            if src.lower().endswith(".hex"):
                params["inlb_hex"] = src
            else:
                params["ins_csv"] = src
        self.output_dir = os.path.abspath(params["out_dir"])
        self.log.clear()
        self._set_running(True)
        self.status_label.setText("Preparing conversion...")
        self.thread = QThread(self)
        self.worker = ConverterWorker(params)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.log.connect(self.log.appendPlainText)
        self.worker.status.connect(self._on_status)
        self.worker.finished.connect(self._on_complete)
        self.worker.failed.connect(self._on_failure)
        self.worker.finished.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def _set_running(self, running):
        self.build_button.setEnabled(not running)
        self.build_button.setText("Building dataset..." if running else "Build input dataset")

    def _on_status(self, message):
        self.status_label.setText(message)
        self.window.statusBar().showMessage(message)

    def _on_complete(self):
        self._set_running(False)
        self.open_button.setEnabled(True)
        self.status_label.setText("Dataset is ready for reconstruction")
        self.window.statusBar().showMessage("Data preparation complete", 5000)
        fade_in(self.log, enabled=self.window.motion_enabled)

    def _on_failure(self, details):
        self._set_running(False)
        self.status_label.setText("Conversion failed")
        self.log.appendPlainText("\nERROR\n" + details)
        QMessageBox.critical(self, "Conversion failed", details)

    def open_output(self):
        if self.output_dir:
            if sys.platform.startswith("win"):
                os.startfile(self.output_dir)
            else:
                import subprocess

                subprocess.Popen(["xdg-open" if sys.platform.startswith("linux") else "open", self.output_dir])


class OverlayComparePage(QWidget):
    GENERATED_COLOR = "#B94842"
    TARGET_COLOR = "#356E9A"

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.generated = None
        self.target = None
        self.load_thread = None
        self.load_worker = None
        self.plotted = False
        self._map_html_path = None
        self._map3d_html_path = None
        self._build()
        self._sync_controls()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(16)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Overlay compare")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Compare a reconstructed trajectory with a reference or surveyed route.")
        subtitle.setObjectName("PageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        reset = QPushButton("Reset view")
        reset.setToolTip("Fit the active comparison to the plot area.")
        reset.clicked.connect(self.reset_plot_view)
        self.save_button = QPushButton("Save comparison")
        self.save_button.setObjectName("AccentButton")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_image)
        header.addWidget(reset)
        header.addWidget(self.save_button)
        root.addLayout(header)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._controls())
        splitter.addWidget(self._workspace())
        splitter.setSizes([390, 850])
        root.addWidget(splitter, 1)

    def _controls(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(350)
        scroll.setMaximumWidth(470)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.setSpacing(12)
        p1 = panel()
        p1.layout().addLayout(section_heading("Comparison sources", "Both files require latitude and longitude columns. Column names are matched flexibly."))
        self.gen_button = QPushButton("Select generated trajectory")
        self.gen_button.setObjectName("PrimaryButton")
        self.gen_button.clicked.connect(lambda: self.select_file("generated"))
        self.gen_status = _label("No generated CSV selected", muted=True, wrap=True)
        self.gen_status.setStyleSheet(f"color: {self.GENERATED_COLOR};")
        self.tgt_button = QPushButton("Select target route")
        self.tgt_button.clicked.connect(lambda: self.select_file("target"))
        self.tgt_status = _label("No target CSV selected", muted=True, wrap=True)
        self.tgt_status.setStyleSheet(f"color: {self.TARGET_COLOR};")
        for w in (self.gen_button, self.gen_status, self.tgt_button, self.tgt_status):
            p1.layout().addWidget(w)
        layout.addWidget(p1)
        p2 = panel()
        p2.layout().addLayout(section_heading("Display configuration"))
        p2.layout().addWidget(_label("Plot mode", muted=True))
        self.mode_group = QButtonGroup(self)
        for text, value, checked in (
            ("Overlay both paths", "both", True),
            ("Generated trajectory only", "generated", False),
            ("Target route only", "target", False),
        ):
            radio = QRadioButton(text)
            radio.setProperty("modeValue", value)
            radio.setChecked(checked)
            radio.toggled.connect(self._on_option_changed)
            self.mode_group.addButton(radio)
            p2.layout().addWidget(radio)
        p2.layout().addWidget(_label("Coordinate view", muted=True))
        view_row = QHBoxLayout()
        self.view_metric = QRadioButton("Metric")
        self.view_degree = QRadioButton("Latitude / longitude")
        self.view_metric.setChecked(True)
        self.view_metric.toggled.connect(self._on_option_changed)
        self.view_degree.toggled.connect(self._on_option_changed)
        view_row.addWidget(self.view_metric)
        view_row.addWidget(self.view_degree)
        view_row.addStretch()
        p2.layout().addLayout(view_row)
        self.metrics_check = QCheckBox("Show deviation metrics")
        self.metrics_check.toggled.connect(self._on_option_changed)
        p2.layout().addWidget(self.metrics_check)
        sample_row = QHBoxLayout()
        sample_row.addWidget(_label("Sampling points", muted=True))
        self.sample_points = QSpinBox()
        self.sample_points.setRange(0, 1000000)
        self.sample_points.setSpecialValueText("All rows")
        self.sample_points.setValue(0)
        self.sample_points.setToolTip("Plot every CSV row by default. Set a positive value only when you intentionally want display sampling.")
        self.sample_points.valueChanged.connect(self._on_option_changed)
        sample_row.addWidget(self.sample_points)
        sample_row.addStretch()
        p2.layout().addLayout(sample_row)
        scale_row = QHBoxLayout()
        scale_row.addWidget(_label("3D vertical scale", muted=True))
        self.altitude_scale = QDoubleSpinBox()
        self.altitude_scale.setRange(0.1, 100.0)
        self.altitude_scale.setDecimals(1)
        self.altitude_scale.setValue(10.0)
        self.altitude_scale.setSuffix("x")
        self.altitude_scale.setToolTip("Visual multiplier for relative altitude in the 3D map only.")
        self.altitude_scale.valueChanged.connect(self._on_option_changed)
        scale_row.addWidget(self.altitude_scale)
        scale_row.addStretch()
        p2.layout().addLayout(scale_row)
        layout.addWidget(p2)
        p3 = panel()
        self.plot_button = QPushButton("Plot comparison")
        self.plot_button.setObjectName("PrimaryButton")
        self.plot_button.clicked.connect(self.plot_comparison)
        self.overlay_progress = QProgressBar()
        self.overlay_progress.setRange(0, 1)
        self.overlay_progress.setValue(0)
        self.overlay_progress.setTextVisible(False)
        self.overlay_status = _label("Load both CSV files to begin.", muted=True, wrap=True)
        p3.layout().addWidget(self.plot_button)
        p3.layout().addWidget(self.overlay_progress)
        p3.layout().addWidget(self.overlay_status)
        layout.addWidget(p3)
        p4 = panel()
        p4.layout().addLayout(section_heading("Comparison summary", "Path coverage, endpoints, and optional deviation statistics."))
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setMinimumHeight(240)
        self.summary.setPlaceholderText("Load the required files and plot the comparison to view its summary.")
        p4.layout().addWidget(self.summary)
        layout.addWidget(p4)
        layout.addStretch()
        scroll.setWidget(host)
        return scroll

    def _workspace(self):
        tabs = QTabWidget()
        chart = panel()
        self.plot_widget = pg.PlotWidget()
        _configure_plot(self.plot_widget, "Trajectory overlay", "East (m)", "North (m)")
        self.plot_widget.setAspectLocked(True)
        self.plot_widget.setMenuEnabled(True)
        self.plot_widget.addLegend(offset=(14, 14))
        self.metrics_banner = QLabel()
        self.metrics_banner.setObjectName("OverlayMetrics")
        self.metrics_banner.hide()
        chart.layout().addWidget(self.plot_widget, 1)
        chart.layout().addWidget(self.metrics_banner)
        tabs.addTab(chart, "Chart")
        altitude = panel()
        self.altitude_compare_plot = pg.PlotWidget()
        _configure_plot(
            self.altitude_compare_plot,
            "Altitude comparison",
            "Along-track distance (km)",
            "Altitude (m)",
        )
        self.altitude_compare_plot.setMenuEnabled(True)
        self.altitude_compare_plot.addLegend(offset=(14, 14))
        self.altitude_residual_plot = pg.PlotWidget()
        _configure_plot(
            self.altitude_residual_plot,
            "",
            "Along-track distance (km)",
            "Gen - target (m)",
        )
        self.altitude_residual_plot.setMenuEnabled(True)
        self.altitude_banner = QLabel()
        self.altitude_banner.setObjectName("OverlayMetrics")
        self.altitude_banner.hide()
        altitude.layout().addWidget(self.altitude_compare_plot, 3)
        altitude.layout().addWidget(self.altitude_residual_plot, 1)
        altitude.layout().addWidget(self.altitude_banner)
        tabs.addTab(altitude, "Altitude")
        self._create_altitude3d_dialog()
        map_panel = panel()
        if MAP_AVAILABLE and QWebEngineView is not None:
            self.map_view = QWebEngineView()
            self.map_view.setMinimumHeight(360)
            configure_web_view(self.map_view)
            map_panel.layout().addWidget(self.map_view, 1)
            self.map_view.setHtml(placeholder_html())
        else:
            self.map_view = None
            hint = _label(missing_map_dependency_text(), muted=True, wrap=True)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            map_panel.layout().addWidget(hint, 1)
        tabs.addTab(map_panel, "2D Map")
        map3d_panel = panel()
        map3d_toolbar = QHBoxLayout()
        self.altitude3d_button = QPushButton("Altitude analysis")
        self.altitude3d_button.setCheckable(True)
        self.altitude3d_button.setToolTip("Show or hide the altitude range analysis popup for the 3D map.")
        self.altitude3d_button.toggled.connect(self._toggle_altitude3d_popup)
        map3d_toolbar.addStretch()
        map3d_toolbar.addWidget(self.altitude3d_button)
        map3d_panel.layout().addLayout(map3d_toolbar)
        if MAP_AVAILABLE and QWebEngineView is not None:
            self.map3d_view = QWebEngineView()
            self.map3d_view.setMinimumHeight(360)
            configure_web_view(self.map3d_view)
            if QWebChannel is not None:
                self.map3d_channel = QWebChannel(self.map3d_view.page())
                self.map3d_selection_bridge = MapSelectionBridge(self)
                self.map3d_channel.registerObject("selectionBridge", self.map3d_selection_bridge)
                self.map3d_view.page().setWebChannel(self.map3d_channel)
            else:
                self.map3d_channel = None
                self.map3d_selection_bridge = None
            map3d_panel.layout().addWidget(self.map3d_view, 1)
            self.map3d_view.setHtml(placeholder_3d_html())
        else:
            self.map3d_view = None
            self.map3d_channel = None
            self.map3d_selection_bridge = None
            hint = _label(missing_map_dependency_text(), muted=True, wrap=True)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            map3d_panel.layout().addWidget(hint, 1)
        tabs.addTab(map3d_panel, "3D Map")
        return tabs

    def _create_altitude3d_dialog(self):
        self.altitude3d_dialog = QDialog(self)
        self.altitude3d_dialog.setWindowTitle("3D map altitude analysis")
        self.altitude3d_dialog.resize(980, 720)
        self.altitude3d_dialog.finished.connect(self._on_altitude3d_dialog_closed)
        layout = QVBoxLayout(self.altitude3d_dialog)
        layout.setContentsMargins(14, 14, 14, 14)
        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        self.altitude3d_view = pg.PlotWidget()
        _configure_plot(self.altitude3d_view, "Altitude analysis projection", "Projected distance", "Projected altitude")
        self.altitude3d_view.setMinimumHeight(360)
        self.altitude3d_view.setMenuEnabled(True)
        self.altitude3d_select_plot = pg.PlotWidget()
        _configure_plot(
            self.altitude3d_select_plot,
            "Select 3D map altitude range",
            "Along-track distance (km)",
            "Altitude (m)",
        )
        self.altitude3d_select_plot.setMinimumHeight(170)
        self.altitude3d_select_plot.setMenuEnabled(True)
        self.altitude3d_region = pg.LinearRegionItem()
        self.altitude3d_region.setZValue(10)
        self.altitude3d_region.sigRegionChangeFinished.connect(self._update_altitude3d_selection)
        self.altitude3d_select_plot.addItem(self.altitude3d_region)
        self.altitude3d_metrics = QLabel("Plot a 3D map trajectory with altitude, then drag the selected range to inspect dips, rises, and slopes.")
        self.altitude3d_metrics.setObjectName("OverlayMetrics")
        lower = QWidget()
        lower_layout = QVBoxLayout(lower)
        lower_layout.setContentsMargins(0, 0, 0, 0)
        lower_layout.addWidget(self.altitude3d_select_plot, 1)
        lower_layout.addWidget(self.altitude3d_metrics)
        split.addWidget(self.altitude3d_view)
        split.addWidget(lower)
        split.setSizes([500, 220])
        layout.addWidget(split, 1)
        self._altitude3d_data = None
        self._altitude3d_updating_region = False
        self._altitude3d_selection_items = []

    def _toggle_altitude3d_popup(self, checked):
        if checked:
            self.altitude3d_dialog.show()
            self.altitude3d_dialog.raise_()
            self.altitude3d_dialog.activateWindow()
        else:
            self.altitude3d_dialog.hide()

    def _on_altitude3d_dialog_closed(self):
        if hasattr(self, "altitude3d_button"):
            self.altitude3d_button.blockSignals(True)
            self.altitude3d_button.setChecked(False)
            self.altitude3d_button.blockSignals(False)

    def select_file(self, kind):
        title = "Select generated trajectory CSV" if kind == "generated" else "Select target route CSV"
        path, _ = QFileDialog.getOpenFileName(self, title, "", "CSV files (*.csv);;All files (*)")
        if not path:
            return
        self._set_loading(True, f"Reading {os.path.basename(path)}...")
        self.load_thread = QThread(self)
        self.load_worker = OverlayLoadWorker(kind, path)
        self.load_worker.moveToThread(self.load_thread)
        self.load_thread.started.connect(self.load_worker.run)
        self.load_worker.progress.connect(self._on_load_progress)
        self.load_worker.finished.connect(self._on_loaded)
        self.load_worker.failed.connect(self._on_load_failure)
        self.load_worker.finished.connect(self.load_thread.quit)
        self.load_worker.failed.connect(self.load_thread.quit)
        self.load_thread.finished.connect(self.load_worker.deleteLater)
        self.load_thread.finished.connect(self.load_thread.deleteLater)
        self.load_thread.start()

    def _mode(self):
        btn = self.mode_group.checkedButton()
        return btn.property("modeValue") if btn else "both"

    def _can_plot(self):
        mode = self._mode()
        if mode == "generated":
            return self.generated is not None
        if mode == "target":
            return self.target is not None
        return self.generated is not None and self.target is not None

    def _sync_controls(self):
        mode = self._mode()
        self.metrics_check.setEnabled(mode == "both")
        if mode != "both":
            self.metrics_check.setChecked(False)
        self.plot_button.setEnabled(self._can_plot())
        if not self._can_plot():
            self.overlay_status.setText("Load the CSV file(s) required by this plot mode.")

    def _on_option_changed(self):
        self._sync_controls()
        if self.plotted and self._can_plot():
            self.plot_comparison()

    def _set_loading(self, loading, message):
        self.gen_button.setEnabled(not loading)
        self.tgt_button.setEnabled(not loading)
        self.plot_button.setEnabled((not loading) and self._can_plot())
        self.overlay_status.setText(message)
        if loading:
            self.overlay_progress.setRange(0, 0)
        else:
            self.overlay_progress.setRange(0, 1)
            self.overlay_progress.setValue(1 if (self.generated or self.target) else 0)

    def _on_load_progress(self, message):
        self.overlay_status.setText(message)
        self.window.statusBar().showMessage(message)

    def _on_loaded(self, kind, data):
        alt_note = f" / {data['altcol']}" if data.get("altcol") else " / no altitude"
        mm_note = f" / {data['mmcol']}" if data.get("mmcol") else ""
        text = f"{data['name']}\n{len(data['lat']):,} points - {data['latcol']} / {data['loncol']}{alt_note}{mm_note}"
        if kind == "generated":
            self.generated = data
            self.gen_status.setText(text)
        else:
            self.target = data
            self.tgt_status.setText(text)
        self._set_loading(False, "Ready to plot." if self._can_plot() else "Load the required CSV.")
        self._sync_controls()

    def _on_load_failure(self, details):
        self._set_loading(False, "Could not load CSV.")
        QMessageBox.critical(self, "Could not load CSV", details)

    def _mm_arrays(self, data):
        total = len(data["lat"])
        mask = np.asarray(data.get("mm_mask", np.zeros(total, dtype=bool)), dtype=bool)
        labels = np.asarray(data.get("mm_label", np.full(total, "", dtype=object)), dtype=object)
        if len(mask) != total:
            mask = np.zeros(total, dtype=bool)
        if len(labels) != total:
            labels = np.full(total, "", dtype=object)
        return mask, labels

    def _add_mm_scatter(self, plot, x, y, data, name):
        mask, _labels = self._mm_arrays(data)
        if not mask.any():
            return
        plot.addItem(
            pg.ScatterPlotItem(
                x=np.asarray(x)[mask],
                y=np.asarray(y)[mask],
                symbol="t1",
                size=12,
                brush=PALETTE["amber"],
                pen=pg.mkPen(PALETTE["surface"], width=1),
                name=name,
            )
        )

    def _draw_path(self, data, coordinates, color, label, degree, annotate):
        if degree:
            x, y = data["lon"], data["lat"]
        else:
            n, e = coordinates
            x, y = e, n
        self.plot_widget.plot(x, y, pen=pg.mkPen(color, width=2), name=label)
        self.plot_widget.addItem(pg.ScatterPlotItem([x[0]], [y[0]], symbol="o", size=11, brush=PALETTE["surface"], pen=pg.mkPen(color, width=2)))
        self.plot_widget.addItem(pg.ScatterPlotItem([x[-1]], [y[-1]], symbol="s", size=11, brush=PALETTE["surface"], pen=pg.mkPen(color, width=2)))
        self._add_mm_scatter(self.plot_widget, x, y, data, f"{label} MM")
        if annotate:
            start = pg.TextItem("start", color=color, anchor=(0, 1))
            start.setPos(x[0], y[0])
            end = pg.TextItem("end", color=color, anchor=(0, 1))
            end.setPos(x[-1], y[-1])
            self.plot_widget.addItem(start)
            self.plot_widget.addItem(end)

    def _sample_source(self, data):
        if data is None:
            return None
        cap = self.sample_points.value()
        total = len(data["lat"])
        if cap <= 0 or total <= cap:
            out = data.copy()
            out["sampled_from"] = total
            return out
        base_idx = np.linspace(0, total - 1, cap).astype(int)
        mm_mask = np.asarray(data.get("mm_mask", np.zeros(total, dtype=bool)), dtype=bool)
        if len(mm_mask) != total:
            mm_mask = np.zeros(total, dtype=bool)
        idx = np.unique(np.r_[base_idx, np.where(mm_mask)[0]])
        out = data.copy()
        out["lat"] = np.asarray(data["lat"])[idx]
        out["lon"] = np.asarray(data["lon"])[idx]
        out["alt"] = np.asarray(data["alt"])[idx] if data.get("alt") is not None else None
        out["mm_mask"] = mm_mask[idx]
        out["mm_label"] = np.asarray(data.get("mm_label", np.full(total, "", dtype=object)), dtype=object)[idx]
        out["sampled_from"] = total
        return out

    def plot_comparison(self):
        if not self._can_plot():
            self.overlay_status.setText("Load the CSV file(s) required by this plot mode.")
            return
        mode = self._mode()
        need_generated = mode in ("both", "generated")
        need_target = mode in ("both", "target")
        generated_data = self._sample_source(self.generated)
        target_data = self._sample_source(self.target)
        generated_ne, target_ne = to_shared_ned(generated_data, target_data)
        degree = self.view_degree.isChecked()
        self.plot_widget.clear()
        self.plot_widget.addLegend(offset=(14, 14))
        if degree:
            lats = []
            if need_generated:
                lats.extend(generated_data["lat"])
            if need_target:
                lats.extend(target_data["lat"])
            ratio = 1.0 / max(np.cos(np.radians(np.mean(lats))), 1e-6)
            self.plot_widget.setAspectLocked(True, ratio=ratio)
            self.plot_widget.setLabel("bottom", "Longitude (degrees)", color=PALETTE["muted"])
            self.plot_widget.setLabel("left", "Latitude (degrees)", color=PALETTE["muted"])
        else:
            self.plot_widget.setAspectLocked(True, ratio=1.0)
            self.plot_widget.setLabel("bottom", "East (m)", color=PALETTE["muted"])
            self.plot_widget.setLabel("left", "North (m)", color=PALETTE["muted"])
        if need_generated:
            self._draw_path(generated_data, generated_ne, self.GENERATED_COLOR, "Generated trajectory", degree, True)
        if need_target:
            self._draw_path(target_data, target_ne, self.TARGET_COLOR, "Target route", degree, not need_generated)
        title = {"generated": "Generated trajectory", "target": "Target route", "both": "Generated trajectory vs target route"}[mode]
        self.plot_widget.setTitle(title, color=PALETTE["ink"], size="11pt")
        self.plot_widget.enableAutoRange()
        metrics = None
        if mode == "both" and self.metrics_check.isChecked():
            distances = cross_track(generated_ne, target_ne)
            metrics = {
                "mean": float(np.mean(distances)),
                "rms": float(np.sqrt(np.mean(distances ** 2))),
                "max": float(np.max(distances)),
                "start_off": float(np.hypot(generated_ne[0][0] - target_ne[0][0], generated_ne[1][0] - target_ne[1][0])),
                "end_off": float(np.hypot(generated_ne[0][-1] - target_ne[0][-1], generated_ne[1][-1] - target_ne[1][-1])),
                "gen_len": _polyline_length(generated_ne[0], generated_ne[1]),
                "tgt_len": _polyline_length(target_ne[0], target_ne[1]),
            }
            self.metrics_banner.setText(f"Mean deviation  {metrics['mean']:.1f} m     RMS  {metrics['rms']:.1f} m     Maximum  {metrics['max']:.1f} m")
            self.metrics_banner.show()
        else:
            self.metrics_banner.hide()
        altitude_metrics = self._draw_altitude_comparison(need_generated, need_target, generated_data, target_data, generated_ne, target_ne)
        self._draw_altitude3d_analysis(need_generated, need_target, generated_data, target_data, generated_ne, target_ne)
        self._write_description(need_generated, need_target, generated_data, target_data, generated_ne, target_ne, metrics, altitude_metrics)
        self.plotted = True
        self.save_button.setEnabled(True)
        self.overlay_status.setText("Comparison plotted.")
        self.window.statusBar().showMessage("Overlay comparison plotted", 5000)
        fade_in(self.plot_widget, enabled=self.window.motion_enabled)
        if self.map_view is not None:
            try:
                path = render_overlay_map(generated_data, target_data, need_generated, need_target, self.GENERATED_COLOR, self.TARGET_COLOR, self._map_html_path)
                if path is None:
                    self.map_view.setHtml(placeholder_html())
                else:
                    self._map_html_path = path
                    self.map_view.load(QUrl.fromLocalFile(path))
            except Exception:
                self.map_view.setHtml(placeholder_html())
        if self.map3d_view is not None:
            try:
                path = render_3d_overlay_map(
                    generated_data,
                    target_data,
                    need_generated,
                    need_target,
                    self.GENERATED_COLOR,
                    self.TARGET_COLOR,
                    self._map3d_html_path,
                    self.altitude_scale.value(),
                )
                if path is None:
                    self.map3d_view.setHtml(placeholder_3d_html())
                else:
                    self._map3d_html_path = path
                    self.map3d_view.load(QUrl.fromLocalFile(path))
            except Exception:
                self.map3d_view.setHtml(placeholder_3d_html())

    def _distance_km(self, coords):
        n, e = coords
        return np.r_[0, np.cumsum(np.hypot(np.diff(n), np.diff(e)))] / 1000.0

    def _plot_altitude_with_gaps(self, distance, altitude, color, name):
        distance = np.asarray(distance, dtype=float)
        altitude = np.asarray(altitude, dtype=float)
        if len(distance) < 2:
            self.altitude_compare_plot.plot(distance, altitude, pen=pg.mkPen(color, width=1.5), name=name)
            return
        step_m = np.diff(distance) * 1000.0
        breaks = list(np.where(step_m > 50.0)[0]) + [len(distance) - 1]
        start = 0
        first = True
        for stop in breaks:
            if stop + 1 > start:
                self.altitude_compare_plot.plot(
                    distance[start : stop + 1],
                    altitude[start : stop + 1],
                    pen=pg.mkPen(color, width=1.5),
                    name=name if first else None,
                )
                first = False
            start = stop + 1

    def _draw_altitude_comparison(self, need_generated, need_target, generated_data, target_data, generated_ne, target_ne):
        self.altitude_compare_plot.clear()
        self.altitude_compare_plot.addLegend(offset=(14, 14))
        self.altitude_residual_plot.clear()
        self.altitude_banner.hide()
        plotted = False
        gen_distance = tgt_distance = None
        if need_generated and generated_data is not None and generated_data.get("alt") is not None:
            gen_distance = self._distance_km(generated_ne)
            self.altitude_compare_plot.plot(
                gen_distance,
                generated_data["alt"],
                pen=pg.mkPen(self.GENERATED_COLOR, width=1.5),
                name="Generated altitude",
            )
            self._add_mm_scatter(self.altitude_compare_plot, gen_distance, generated_data["alt"], generated_data, "Generated MM")
            plotted = True
        if need_target and target_data is not None and target_data.get("alt") is not None:
            tgt_distance = self._distance_km(target_ne)
            self._plot_altitude_with_gaps(tgt_distance, target_data["alt"], self.TARGET_COLOR, "Target altitude")
            self._add_mm_scatter(self.altitude_compare_plot, tgt_distance, target_data["alt"], target_data, "Target MM")
            plotted = True
        metrics = None
        residual_plotted = False
        if (
            need_generated
            and need_target
            and generated_data is not None
            and target_data is not None
            and generated_data.get("alt") is not None
            and target_data.get("alt") is not None
            and gen_distance is not None
            and tgt_distance is not None
        ):
            gen_alt = np.asarray(generated_data["alt"], dtype=float)
            tgt_alt = np.asarray(target_data["alt"], dtype=float)
            finite_target = np.isfinite(tgt_distance) & np.isfinite(tgt_alt)
            finite_generated = np.isfinite(gen_distance) & np.isfinite(gen_alt)
            if finite_target.sum() >= 2 and finite_generated.any():
                interp = np.interp(gen_distance[finite_generated], tgt_distance[finite_target], tgt_alt[finite_target])
                residual = gen_alt[finite_generated] - interp
                self.altitude_residual_plot.plot(
                    gen_distance[finite_generated],
                    residual,
                    pen=pg.mkPen("#d64b40", width=1.1),
                )
                self.altitude_residual_plot.addLine(y=0, pen=pg.mkPen("#172230", width=0.8))
                self.altitude_residual_plot.setTitle(
                    f"Residual RMS {np.sqrt(np.mean(residual ** 2)):.2f} m",
                    color=PALETTE["ink"],
                    size="10pt",
                )
                self.altitude_residual_plot.enableAutoRange()
                residual_plotted = True
                metrics = {
                    "rms": float(np.sqrt(np.mean(residual ** 2))),
                    "max_abs": float(np.max(np.abs(residual))),
                    "mean": float(np.mean(residual)),
                    "gen_min": float(np.nanmin(gen_alt)),
                    "gen_max": float(np.nanmax(gen_alt)),
                    "target_min": float(np.nanmin(tgt_alt)),
                    "target_max": float(np.nanmax(tgt_alt)),
                }
                self.altitude_banner.setText(
                    f"Altitude residual RMS  {metrics['rms']:.1f} m     "
                    f"Mean  {metrics['mean']:.1f} m     Max |error|  {metrics['max_abs']:.1f} m"
                )
                self.altitude_banner.show()
        if not plotted:
            self.altitude_compare_plot.setTitle(
                "Altitude comparison - Altitude_m not available in selected CSV file(s)",
                color=PALETTE["muted"],
                size="11pt",
            )
        else:
            self.altitude_compare_plot.setTitle("Altitude comparison", color=PALETTE["ink"], size="11pt")
            self.altitude_compare_plot.enableAutoRange()
        if not residual_plotted:
            self.altitude_residual_plot.setTitle(
                "Vertical target comparison unavailable or intentionally omitted",
                color=PALETTE["muted"],
                size="10pt",
            )
            self.altitude_residual_plot.addLine(y=0, pen=pg.mkPen("#172230", width=0.8))
        return metrics

    def _clear_altitude3d_view(self):
        if self.altitude3d_view is None:
            return
        self.altitude3d_view.clear()

    def _clear_altitude3d_selection_items(self):
        if self.altitude3d_select_plot is None:
            return
        for item in getattr(self, "_altitude3d_selection_items", []):
            self.altitude3d_select_plot.removeItem(item)
        self._altitude3d_selection_items = []

    def _project_altitude3d(self, pos):
        pos = np.asarray(pos, dtype=float)
        if pos.size == 0:
            return np.asarray([]), np.asarray([])
        x = pos[:, 0] + pos[:, 1] * 0.45
        y = pos[:, 2] + pos[:, 1] * 0.20
        return x, y

    def _add_altitude3d_line(self, pos, color, width=2.0, name=None):
        if self.altitude3d_view is None or len(pos) < 2:
            return
        x, y = self._project_altitude3d(pos)
        self.altitude3d_view.plot(x, y, pen=pg.mkPen(color, width=width), name=name)

    def _set_altitude3d_dataset(self, name, n, e, alt, color, selected_label=None, mm_mask=None, mm_label=None):
        if self.altitude3d_view is None or self.altitude3d_select_plot is None:
            return False
        n = np.asarray(n, dtype=float)
        e = np.asarray(e, dtype=float)
        alt = np.asarray(alt, dtype=float)
        finite = np.isfinite(n) & np.isfinite(e) & np.isfinite(alt)
        if finite.sum() < 2:
            self._altitude3d_data = None
            self._clear_altitude3d_view()
            self._clear_altitude3d_selection_items()
            self.altitude3d_metrics.setText("Altitude analysis requires at least two finite selected altitude points.")
            return False
        if mm_mask is None:
            mm_mask = np.zeros(len(n), dtype=bool)
        else:
            mm_mask = np.asarray(mm_mask, dtype=bool)
            if len(mm_mask) != len(n):
                mm_mask = np.zeros(len(n), dtype=bool)
        if mm_label is None:
            mm_label = np.full(len(n), "", dtype=object)
        else:
            mm_label = np.asarray(mm_label, dtype=object)
            if len(mm_label) != len(n):
                mm_label = np.full(len(n), "", dtype=object)
        n = n[finite]
        e = e[finite]
        alt = alt[finite]
        mm_mask = mm_mask[finite]
        mm_label = mm_label[finite]
        distance_km = np.r_[0, np.cumsum(np.hypot(np.diff(n), np.diff(e)))] / 1000.0
        alt_rel = (alt - np.nanmin(alt)) * self.altitude_scale.value()
        alt_rel = alt_rel - np.nanmean(alt_rel)
        pos = np.column_stack((e - np.nanmean(e), n - np.nanmean(n), alt_rel))
        if len(pos) > 4000:
            display_idx = np.unique(np.linspace(0, len(pos) - 1, 4000).astype(int))
        else:
            display_idx = np.arange(len(pos))
        self._altitude3d_data = {
            "name": name,
            "distance_km": distance_km,
            "alt": alt,
            "pos": pos,
            "pos_display": pos[display_idx],
            "base_color": color,
            "mm_mask": mm_mask,
            "mm_label": mm_label,
        }

        self.altitude3d_select_plot.clear()
        self._altitude3d_selection_items = []
        if len(distance_km) > 5000:
            plot_idx = np.unique(np.linspace(0, len(distance_km) - 1, 5000).astype(int))
        else:
            plot_idx = np.arange(len(distance_km))
        self.altitude3d_select_plot.plot(distance_km[plot_idx], alt[plot_idx], pen=pg.mkPen(color, width=1.4), name="Altitude")
        if mm_mask.any():
            self.altitude3d_select_plot.addItem(
                pg.ScatterPlotItem(
                    x=distance_km[mm_mask],
                    y=alt[mm_mask],
                    symbol="t1",
                    size=12,
                    brush=PALETTE["amber"],
                    pen=pg.mkPen(PALETTE["surface"], width=1),
                    name="MM markers",
                )
            )
        self.altitude3d_select_plot.addItem(self.altitude3d_region)
        full_min = float(distance_km[0])
        full_max = float(distance_km[-1])
        self._altitude3d_updating_region = True
        self.altitude3d_region.setBounds((full_min, full_max))
        self.altitude3d_region.setRegion((full_min, full_max) if selected_label else (full_min + (full_max - full_min) * 0.35, full_min + (full_max - full_min) * 0.65))
        self._altitude3d_updating_region = False
        self.altitude3d_select_plot.enableAutoRange()
        self._update_altitude3d_selection()
        if selected_label:
            self.altitude3d_metrics.setText(f"{selected_label}     {self.altitude3d_metrics.text()}")
        return True

    def _on_map3d_selection_payload(self, payload):
        try:
            data = json.loads(payload)
            coords = np.asarray(data.get("coordinates") or [], dtype=float)
        except Exception as exc:
            QMessageBox.warning(self, "3D map selection", f"Could not read selected map range: {exc}")
            return
        if coords.ndim != 2 or coords.shape[1] < 3 or len(coords) < 2:
            self.overlay_status.setText("3D map box selection did not include enough trajectory points.")
            return
        lon = coords[:, 0]
        lat = coords[:, 1]
        alt = coords[:, 2]
        lat0 = float(np.nanmean(lat))
        lon0 = float(np.nanmean(lon))
        n = (lat - lat0) * 111320.0
        e = (lon - lon0) * 111320.0 * max(np.cos(np.radians(lat0)), 1e-6)
        label = data.get("label") or "3D map selection"
        color = data.get("color") or self.GENERATED_COLOR
        if self._set_altitude3d_dataset(label, n, e, alt, color, selected_label=f"Map box selected {len(coords):,} points"):
            self.altitude3d_button.setChecked(True)
            self.overlay_status.setText(f"3D map box selected {len(coords):,} trajectory points.")

    def _draw_altitude3d_analysis(self, need_generated, need_target, generated_data, target_data, generated_ne, target_ne):
        if self.altitude3d_view is None or self.altitude3d_select_plot is None:
            return
        source = None
        coords = None
        color = self.GENERATED_COLOR
        if need_generated and generated_data is not None and generated_data.get("alt") is not None:
            source = generated_data
            coords = generated_ne
            color = self.GENERATED_COLOR
        elif need_target and target_data is not None and target_data.get("alt") is not None:
            source = target_data
            coords = target_ne
            color = self.TARGET_COLOR
        if source is None or coords is None:
            self._altitude3d_data = None
            self._clear_altitude3d_view()
            self._clear_altitude3d_selection_items()
            self.altitude3d_select_plot.clear()
            self.altitude3d_select_plot.addItem(self.altitude3d_region)
            self.altitude3d_metrics.setText("Altitude 3D analysis requires a plotted CSV with altitude values.")
            return

        n = np.asarray(coords[0], dtype=float)
        e = np.asarray(coords[1], dtype=float)
        alt = np.asarray(source["alt"], dtype=float)
        mm_mask, mm_label = self._mm_arrays(source)
        self._set_altitude3d_dataset(source["name"], n, e, alt, color, mm_mask=mm_mask, mm_label=mm_label)

    def _selected_altitude3d_indices(self):
        if not self._altitude3d_data:
            return None
        distance = self._altitude3d_data["distance_km"]
        lo, hi = sorted(self.altitude3d_region.getRegion())
        idx = np.where((distance >= lo) & (distance <= hi))[0]
        if len(idx) < 2:
            nearest = int(np.argmin(np.abs(distance - ((lo + hi) * 0.5))))
            start = max(0, nearest - 1)
            stop = min(len(distance), nearest + 2)
            idx = np.arange(start, stop)
        return idx

    def _altitude3d_metrics_text(self, idx):
        data = self._altitude3d_data
        distance = data["distance_km"][idx]
        alt = data["alt"][idx]
        seg_m = np.diff(distance) * 1000.0
        dz = np.diff(alt)
        valid = seg_m > 1e-9
        slopes = np.divide(dz[valid], seg_m[valid], out=np.zeros(valid.sum(), dtype=float), where=seg_m[valid] > 0) * 100.0
        min_alt_i = int(np.argmin(alt))
        min_alt = float(alt[min_alt_i])
        max_alt = float(np.max(alt))
        start_alt = float(alt[0])
        end_alt = float(alt[-1])
        dip_depth = float(max(0.0, np.max(alt[: min_alt_i + 1]) - min_alt))
        rise_after_dip = float(max(0.0, np.max(alt[min_alt_i:]) - min_alt))
        if slopes.size:
            min_slope = float(np.min(slopes))
            max_slope = float(np.max(slopes))
        else:
            min_slope = max_slope = 0.0
        return (
            f"{data['name']}     Range {distance[0]:.3f}-{distance[-1]:.3f} km     "
            f"Min/Max alt {min_alt:.2f}/{max_alt:.2f} m     "
            f"Dip depth {dip_depth:.2f} m     Rise after dip {rise_after_dip:.2f} m     "
            f"Net {end_alt - start_alt:+.2f} m     "
            f"Steepest dip {min_slope:.2f}%     Steepest rise {max_slope:.2f}%"
        )

    def _update_altitude3d_selection(self):
        if getattr(self, "_altitude3d_updating_region", False) or not self._altitude3d_data:
            return
        idx = self._selected_altitude3d_indices()
        if idx is None or len(idx) < 2:
            return
        data = self._altitude3d_data
        pos = data["pos"]
        pos_display = data.get("pos_display", pos)
        alt = data["alt"]
        distance = data["distance_km"]
        self._clear_altitude3d_view()
        self._clear_altitude3d_selection_items()
        self.altitude3d_view.showGrid(x=True, y=True, alpha=0.16)
        self._add_altitude3d_line(pos_display, "#8D959C", width=1.4, name="Full route")
        mm_mask = np.asarray(data.get("mm_mask", np.zeros(len(pos), dtype=bool)), dtype=bool)
        if len(mm_mask) == len(pos) and mm_mask.any():
            mm_x, mm_y = self._project_altitude3d(pos[mm_mask])
            self.altitude3d_view.addItem(
                pg.ScatterPlotItem(
                    mm_x,
                    mm_y,
                    symbol="t1",
                    size=12,
                    brush=PALETTE["amber"],
                    pen=pg.mkPen(PALETTE["surface"], width=1),
                    name="MM markers",
                )
            )

        selected = pos[idx]
        selected_alt = alt[idx]
        if len(selected) > 3500:
            draw_idx = np.unique(np.linspace(0, len(selected) - 1, 3500).astype(int))
            selected_draw = selected[draw_idx]
            selected_alt_draw = selected_alt[draw_idx]
        else:
            selected_draw = selected
            selected_alt_draw = selected_alt
        run_kind = None
        run_points = []

        def flush_run():
            if run_kind is None or len(run_points) < 2:
                return
            if run_kind == "rise":
                self._add_altitude3d_line(run_points, "#20A464", width=4.0)
            elif run_kind == "dip":
                self._add_altitude3d_line(run_points, "#1E88E5", width=4.0)
            else:
                self._add_altitude3d_line(run_points, "#EAB94A", width=3.0)

        for i in range(1, len(selected_draw)):
            delta = selected_alt_draw[i] - selected_alt_draw[i - 1]
            kind = "rise" if delta > 0.02 else "dip" if delta < -0.02 else "flat"
            if kind != run_kind:
                flush_run()
                run_kind = kind
                run_points = [selected_draw[i - 1]]
            run_points.append(selected_draw[i])
        flush_run()

        min_i = idx[int(np.argmin(selected_alt))]
        max_i = idx[int(np.argmax(selected_alt))]
        marker_pos = np.asarray([pos[min_i], pos[max_i]], dtype=float)
        mx, my = self._project_altitude3d(marker_pos)
        self.altitude3d_view.addItem(
            pg.ScatterPlotItem(
                mx,
                my,
                symbol="o",
                size=12,
                brush=[pg.mkBrush("#1E88E5"), pg.mkBrush("#20A464")],
                pen=pg.mkPen(PALETTE["surface"], width=1.2),
            )
        )
        seg_m = np.diff(distance[idx]) * 1000.0
        dz = np.diff(alt[idx])
        valid = seg_m > 1e-9
        if valid.any():
            slopes = np.divide(dz[valid], seg_m[valid], out=np.zeros(valid.sum(), dtype=float), where=seg_m[valid] > 0)
            valid_left = idx[:-1][valid]
            dip_left = int(valid_left[int(np.argmin(slopes))])
            rise_left = int(valid_left[int(np.argmax(slopes))])
            for left, color_hex, width in ((dip_left, "#1E88E5", 3.0), (rise_left, "#20A464", 3.0)):
                item = self.altitude3d_select_plot.plot(
                    distance[left : left + 2],
                    alt[left : left + 2],
                    pen=pg.mkPen(color_hex, width=width),
                )
                self._altitude3d_selection_items.append(item)
        self.altitude3d_metrics.setText(self._altitude3d_metrics_text(idx))
        self.altitude3d_view.enableAutoRange()

    def _write_description(self, need_generated, need_target, generated_data, target_data, generated_ne, target_ne, metrics, altitude_metrics=None):
        lines = ["PATHS"]
        for name, data, coords in (
            ("Generated trajectory", generated_data, generated_ne),
            ("Target route", target_data, target_ne),
        ):
            if data is None or (name.startswith("Generated") and not need_generated) or (name.startswith("Target") and not need_target):
                continue
            length = _polyline_length(coords[0], coords[1]) / 1000.0
            sampled_from = data.get("sampled_from", len(data["lat"]))
            point_text = f"{len(data['lat']):,}"
            if sampled_from != len(data["lat"]):
                point_text += f" displayed from {sampled_from:,}"
            mm_mask, _mm_labels = self._mm_arrays(data)
            lines.extend(
                [
                    name,
                    f"  File: {data['name']}",
                    f"  Points: {point_text}",
                    f"  MM markers: {int(mm_mask.sum()):,}" if data.get("mmcol") else "  MM markers: not available",
                    f"  Length: {length:.2f} km",
                    f"  Altitude: {'available' if data.get('alt') is not None else 'not available'}",
                    f"  Start: {data['lat'][0]:.6f}, {data['lon'][0]:.6f}",
                    f"  End: {data['lat'][-1]:.6f}, {data['lon'][-1]:.6f}",
                    "",
                ]
            )
        lines.append("Circle = start - Square = end")
        if metrics:
            lines.extend(
                [
                    "",
                    "DEVIATION",
                    f"  Mean: {metrics['mean']:.2f} m",
                    f"  RMS: {metrics['rms']:.2f} m",
                    f"  Maximum: {metrics['max']:.2f} m",
                    f"  Start offset: {metrics['start_off']:.2f} m",
                    f"  End offset: {metrics['end_off']:.2f} m",
                ]
            )
        if altitude_metrics:
            lines.extend(
                [
                    "",
                    "ALTITUDE",
                    f"  RMS residual: {altitude_metrics['rms']:.2f} m",
                    f"  Mean residual: {altitude_metrics['mean']:.2f} m",
                    f"  Maximum absolute residual: {altitude_metrics['max_abs']:.2f} m",
                    f"  Generated min / max: {altitude_metrics['gen_min']:.2f} / {altitude_metrics['gen_max']:.2f} m",
                    f"  Target min / max: {altitude_metrics['target_min']:.2f} / {altitude_metrics['target_max']:.2f} m",
                ]
            )
        self.summary.setPlainText("\n".join(lines))

    def save_image(self):
        if not self.plotted:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save overlay comparison", "trajectory_overlay.png", "PNG image (*.png);;PDF document (*.pdf);;SVG image (*.svg)")
        if not path:
            return
        root, ext = os.path.splitext(path)
        if not ext:
            path = path + ".png"
            ext = ".png"
        try:
            ext = ext.lower()
            if ext == ".png":
                if not self.plot_widget.grab().save(path, "PNG", 100):
                    raise RuntimeError("Qt could not write the PNG file.")
            elif ext == ".pdf":
                writer = QPdfWriter(path)
                writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
                writer.setResolution(150)
                pix = self.plot_widget.grab()
                painter = QPainter(writer)
                rect = painter.viewport()
                size = pix.size()
                size.scale(rect.size(), Qt.AspectRatioMode.KeepAspectRatio)
                painter.setViewport(rect.x(), rect.y(), size.width(), size.height())
                painter.setWindow(pix.rect())
                painter.drawPixmap(0, 0, pix)
                painter.end()
            elif ext == ".svg":
                gen = QSvgGenerator()
                gen.setFileName(path)
                gen.setSize(self.plot_widget.size())
                gen.setViewBox(self.plot_widget.rect())
                gen.setTitle("Trajectory overlay comparison")
                painter = QPainter(gen)
                self.plot_widget.render(painter)
                painter.end()
            else:
                raise ValueError("Choose PNG, PDF, or SVG output.")
            self.window.statusBar().showMessage(f"Saved comparison to {path}", 5000)
        except Exception as exc:
            QMessageBox.critical(self, "Save failed", str(exc))

    def reset_plot_view(self):
        self.plot_widget.enableAutoRange()
        self.altitude_compare_plot.enableAutoRange()
        self.altitude_residual_plot.enableAutoRange()
        if self.altitude3d_select_plot is not None:
            self.altitude3d_select_plot.enableAutoRange()
        if self.altitude3d_view is not None and self._altitude3d_data:
            self.altitude3d_view.enableAutoRange()
        self.window.statusBar().showMessage("Comparison view reset", 3000)


class AboutPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(16)
        title = QLabel("About")
        title.setObjectName("PageTitle")
        subtitle = QLabel("ILI trajectory analysis built for confident engineering review.")
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)
        about_layout = QVBoxLayout()
        about_layout.setSpacing(20)
        about = panel(about_layout)
        about.setObjectName("AboutPanel")
        sections = [
            ("A Focused Workspace for ILI Navigation Analysis", "IPIG Navigation & Trajectory Studio is a dedicated desktop environment for analysing the movement of an in-line inspection pig throughout a pipeline run. It brings data preparation, run configuration, trajectory review, visual interpretation, and structured export into a single professional workspace. The application is intended to help analysts move from complex field datasets to a clear and reviewable representation of the run."),
            ("Operational Significance", "Trajectory information gives inspection data the spatial context required for meaningful engineering interpretation. A coherent representation of pig movement supports the correlation of inspection observations with the pipeline route, reference locations, and available field records. This improves communication between analysis, integrity, and field teams when reviewing where notable events may have occurred during a run."),
            ("Purpose-Built for Inspection Data", "The workspace is designed around the principal information sources associated with an ILI operation, including inertial measurements, multiple odometer channels, and known reference markers. Independent wheel calibration and clear source validation help analysts configure each run appropriately. Large datasets are handled through a guided workflow that keeps attention on data quality and the resulting trajectory rather than internal processing detail."),
            ("Clear, Evidence-Led Review", "Interactive trajectory and attitude visualisations provide an immediate view of run behaviour and make it easier to examine the relationship between the reconstructed path and available reference information. Visible processing status, configuration controls, and concise diagnostics allow analysts to identify warnings, verify assumptions, and determine where additional review may be appropriate."),
            ("Consistent Analytical Outputs", "Analysis-ready exports support further engineering review, reporting, visualisation, and controlled integration with downstream workflows. By keeping preparation, reconstruction, review, and export within one environment, the software reduces avoidable handling steps and promotes a more consistent approach across separate inspection runs."),
            ("Professional Use and Interpretation", "The application is an engineering analysis aid and does not replace qualified technical judgement. Results should be considered alongside source-data quality, run documentation, field records, operational context, and established integrity procedures before supporting location-sensitive or operational decisions."),
        ]
        for i, (head, body) in enumerate(sections):
            box = QVBoxLayout()
            box.setSpacing(7)
            h = QLabel(head)
            h.setObjectName("AboutSectionTitle")
            b = _label(body, muted=True, wrap=True)
            b.setObjectName("AboutBody")
            b.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            box.addWidget(h)
            box.addWidget(b)
            about_layout.addLayout(box)
            if i != len(sections) - 1:
                div = QFrame()
                div.setFrameShape(QFrame.Shape.HLine)
                div.setObjectName("AboutDivider")
                about_layout.addWidget(div)
        layout.addWidget(about)
        credits = panel()
        credits.layout().setSpacing(5)
        credits.layout().addWidget(QLabel("Developed by", objectName="SectionTitle"))
        team = QLabel("Kinben Electronics Team")
        team.setStyleSheet("font-weight: 600;")
        devs = QLabel("Developers - Akash Yadav - Hardik Khatri")
        devs.setObjectName("Muted")
        credits.layout().addWidget(team)
        credits.layout().addWidget(devs)
        layout.addWidget(credits)
        layout.addStretch()
        scroll.setWidget(host)
        root.addWidget(scroll)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.motion_enabled = True
        self.nav_buttons = []
        self.setWindowTitle("IPIG Navigation & Trajectory Studio")
        self.resize(1440, 900)
        self.setMinimumSize(1100, 720)
        root = QWidget()
        root.setObjectName("AppRoot")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(self._sidebar())
        self.stack = QStackedWidget()
        self.pages = [TrajectoryPage(self), ConverterPage(self), OverlayComparePage(self), AboutPage()]
        for page in self.pages:
            self.stack.addWidget(page)
        shell.addWidget(self.stack, 1)
        self.statusBar().showMessage("Ready")
        for i, key in enumerate(("Ctrl+1", "Ctrl+2", "Ctrl+3", "Ctrl+4")):
            action = QAction(self)
            action.setShortcut(key)
            action.triggered.connect(lambda _=False, idx=i: self._navigate(idx))
            self.addAction(action)
        self._navigate(0, animate=False)
        from PyQt6.QtCore import QTimer

        QTimer.singleShot(80, lambda: fade_in(self.stack.currentWidget(), enabled=self.motion_enabled))

    def _sidebar(self):
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(218)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(16, 24, 16, 18)
        layout.setSpacing(8)
        brand = QLabel("IPIG NAVIGATION\nTRAJECTORY STUDIO")
        brand.setObjectName("Brand")
        brand.setWordWrap(True)
        layout.addWidget(brand)
        layout.addSpacing(24)
        for i, (text, tip) in enumerate(
            [("Reconstruction", "Ctrl+1"), ("Data preparation", "Ctrl+2"), ("Overlay compare", "Ctrl+3"), ("About", "Ctrl+4")]
        ):
            button = QPushButton(text)
            button.setObjectName("NavButton")
            button.setProperty("active", False)
            button.setToolTip(tip)
            button.clicked.connect(lambda _=False, idx=i: self._navigate(idx))
            self.nav_buttons.append(button)
            layout.addWidget(button)
        layout.addStretch()
        motion = QCheckBox("Interface motion")
        motion.setChecked(True)
        motion.setStyleSheet("color: #DCE4E8;")
        motion.toggled.connect(self._set_motion)
        layout.addWidget(motion)
        version = QLabel("Desktop preview - 0.1")
        version.setObjectName("Version")
        layout.addWidget(version)
        return side

    def _navigate(self, index, animate=True):
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setProperty("active", i == index)
            button.style().unpolish(button)
            button.style().polish(button)
        if animate:
            fade_in(self.stack.currentWidget(), enabled=self.motion_enabled)

    def _set_motion(self, enabled):
        self.motion_enabled = enabled
        self.statusBar().showMessage("Interface motion enabled" if enabled else "Reduced motion enabled", 3000)
