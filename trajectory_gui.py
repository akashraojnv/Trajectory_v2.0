"""Universal PyQt6 frontend for reconstruct_trajectory.py."""
import json
import os
import sys
import traceback

os.environ.setdefault("QT_API","pyqt6")

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("qtagg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure
from PyQt6 import QtCore, QtWidgets

import reconstruct_trajectory as rt


def trajectory_distance_km(df):
    if {"North_m","East_m"}.issubset(df.columns):
        step=np.hypot(np.diff(df.North_m),np.diff(df.East_m))
    else:
        lat=df.Latitude.to_numpy(float); lon=df.Longitude.to_numpy(float)
        step=np.hypot(np.diff(lat)*110540,
                      np.diff(lon)*111320*np.cos(np.radians(np.nanmean(lat))))
    return np.r_[0,np.cumsum(step)]/1000


def read_reconstruction(path):
    d=pd.read_csv(path)
    required={"Time_s","Latitude","Longitude","Altitude_m"}
    if not required.issubset(d.columns):
        raise ValueError(f"trajectory is missing columns: {sorted(required-set(d.columns))}")
    if not {"North_m","East_m","Down_m"}.issubset(d.columns):
        lat0,lon0,h0=d.loc[0,["Latitude","Longitude","Altitude_m"]]
        n,e,_=rt.geodetic_to_ned(d.Latitude,d.Longitude,d.Altitude_m,lat0,lon0,h0)
        d["North_m"]=n; d["East_m"]=e; d["Down_m"]=-(d.Altitude_m-h0)
    return d


class ReconWorker(QtCore.QThread):
    progress=QtCore.pyqtSignal(str)
    completed=QtCore.pyqtSignal(object)
    failed=QtCore.pyqtSignal(str)

    def __init__(self,config):
        super().__init__(); self.config=config

    def run(self):
        try:
            c=self.config
            log=lambda s:self.progress.emit(str(s))
            out,meta=rt.reconstruct(c["input"],c["wheel"],c["cpr"],c["tau"],
                                    c["step"],log,c["heading"])
            os.makedirs(c["output"],exist_ok=True)
            ned=os.path.join(c["output"],"trajectory_ned.csv")
            out.to_csv(ned,index=False)
            out[["Time_s","Latitude","Longitude","Altitude_m"]].to_csv(
                os.path.join(c["output"],"trajectory_latlon.csv"),index=False)
            rt.structural_checks(out,meta,log)
            metrics=None
            if c["target"]:
                dist=rt.score(out,meta,c["target"],log)
                metrics=dict(mean=float(dist.mean()),median=float(np.median(dist)),
                             rms=float(np.sqrt(np.mean(dist**2))),
                             p95=float(np.percentile(dist,95)),maximum=float(dist.max()))
                rt.make_plots(out,meta,c["target"],c["output"],log)
            self.completed.emit(dict(path=ned,out=out,meta=meta,metrics=metrics))
        except Exception:
            self.failed.emit(traceback.format_exc())


class PlotPanel(QtWidgets.QWidget):
    def __init__(self,nrows=1):
        super().__init__()
        self.figure=Figure(figsize=(9,6),layout="constrained")
        self.canvas=FigureCanvas(self.figure)
        self.toolbar=NavigationToolbar(self.canvas,self)
        layout=QtWidgets.QVBoxLayout(self); layout.setContentsMargins(2,2,2,2)
        layout.addWidget(self.toolbar); layout.addWidget(self.canvas)
        axes=self.figure.subplots(nrows,1,sharex=nrows>1)
        self.axes=list(np.atleast_1d(axes))

    def reset(self):
        for ax in self.axes: ax.clear()

    def draw(self):
        self.canvas.draw_idle()


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ILI Trajectory Reconstruction Studio")
        self.resize(1450,900)
        self.settings=QtCore.QSettings("TrajectoryTools","ILIStudio")
        self.rec=None; self.meta=None; self.metrics=None; self.worker=None
        self._build()
        self._restore()

    def _build(self):
        root=QtWidgets.QWidget(); self.setCentralWidget(root)
        outer=QtWidgets.QVBoxLayout(root)

        paths=QtWidgets.QGroupBox("Dataset")
        form=QtWidgets.QGridLayout(paths)
        self.input_edit=QtWidgets.QLineEdit()
        self.output_edit=QtWidgets.QLineEdit()
        self.target_edit=QtWidgets.QLineEdit()
        for row,(label,edit,callback) in enumerate([
            ("Input folder",self.input_edit,self.pick_input),
            ("Output folder",self.output_edit,self.pick_output),
            ("Target CSV (optional)",self.target_edit,self.pick_target)]):
            button=QtWidgets.QPushButton("Browse…"); button.clicked.connect(callback)
            form.addWidget(QtWidgets.QLabel(label),row,0); form.addWidget(edit,row,1)
            form.addWidget(button,row,2)
        self.inspect_label=QtWidgets.QLabel("Select an input folder to validate the dataset.")
        self.inspect_label.setWordWrap(True)
        form.addWidget(self.inspect_label,3,0,1,3)
        outer.addWidget(paths)

        controls=QtWidgets.QHBoxLayout()
        params=QtWidgets.QGroupBox("Reconstruction settings")
        grid=QtWidgets.QGridLayout(params)
        self.wheel=self._spin(.001,2,.1266,4," m")
        self.cpr=self._spin(0,4096,0,0,""); self.cpr.setSpecialValueText("Auto")
        self.tau=self._spin(10,10000,600,0," s")
        self.step=self._spin(.1,100,1,2," m")
        self.heading=QtWidgets.QComboBox()
        self.heading.addItem("Marker-smoothed (recommended)","marker-smooth")
        self.heading.addItem("Raw gyro + segment anchoring","none")
        fields=[("Wheel diameter",self.wheel),("Counts/revolution",self.cpr),
                ("Leveling time constant",self.tau),("Output spacing",self.step),
                ("Heading refinement",self.heading)]
        for i,(label,widget) in enumerate(fields):
            grid.addWidget(QtWidgets.QLabel(label),i//3*2,i%3)
            grid.addWidget(widget,i//3*2+1,i%3)
        controls.addWidget(params,1)

        actions=QtWidgets.QGroupBox("Actions")
        buttons=QtWidgets.QGridLayout(actions)
        self.run_button=QtWidgets.QPushButton("Run reconstruction")
        self.run_button.setDefault(True); self.run_button.clicked.connect(self.run_reconstruction)
        load=QtWidgets.QPushButton("Load trajectory CSV"); load.clicked.connect(self.load_trajectory)
        refresh=QtWidgets.QPushButton("Refresh plots"); refresh.clicked.connect(self.refresh_plots)
        clear=QtWidgets.QPushButton("Clear target"); clear.clicked.connect(lambda:self.target_edit.clear())
        buttons.addWidget(self.run_button,0,0,1,2); buttons.addWidget(load,1,0)
        buttons.addWidget(refresh,1,1); buttons.addWidget(clear,2,0,1,2)
        controls.addWidget(actions)
        outer.addLayout(controls)

        self.progress=QtWidgets.QProgressBar(); self.progress.setRange(0,1); self.progress.setValue(0)
        self.progress.setTextVisible(False); outer.addWidget(self.progress)

        self.tabs=QtWidgets.QTabWidget()
        self.ned_plot=PlotPanel(); self.geo_plot=PlotPanel()
        self.alt_plot=PlotPanel(2)
        self.summary=QtWidgets.QPlainTextEdit(); self.summary.setReadOnly(True)
        self.log=QtWidgets.QPlainTextEdit(); self.log.setReadOnly(True)
        self.tabs.addTab(self.ned_plot,"NED plan")
        self.tabs.addTab(self.geo_plot,"Latitude / Longitude")
        self.tabs.addTab(self.alt_plot,"Altitude")
        self.tabs.addTab(self.summary,"Summary")
        self.tabs.addTab(self.log,"Run log")
        outer.addWidget(self.tabs,1)
        self.statusBar().showMessage("Ready")

        self.input_edit.editingFinished.connect(self.inspect_dataset)
        self.target_edit.editingFinished.connect(self.refresh_plots)

    def _spin(self,lo,hi,value,decimals,suffix):
        w=QtWidgets.QDoubleSpinBox(); w.setRange(lo,hi); w.setValue(value)
        w.setDecimals(decimals); w.setSuffix(suffix); w.setMinimumWidth(125)
        return w

    def _restore(self):
        self.input_edit.setText(self.settings.value("input",""))
        self.output_edit.setText(self.settings.value("output",""))
        self.target_edit.setText(self.settings.value("target",""))
        if self.input_edit.text(): self.inspect_dataset()

    def closeEvent(self,event):
        self.settings.setValue("input",self.input_edit.text())
        self.settings.setValue("output",self.output_edit.text())
        self.settings.setValue("target",self.target_edit.text())
        super().closeEvent(event)

    def pick_input(self):
        path=QtWidgets.QFileDialog.getExistingDirectory(self,"Select sensor input folder")
        if path:
            self.input_edit.setText(path)
            if not self.output_edit.text():
                self.output_edit.setText(os.path.join(path,"trajectory_output"))
            self.inspect_dataset()

    def pick_output(self):
        path=QtWidgets.QFileDialog.getExistingDirectory(self,"Select output folder")
        if path:self.output_edit.setText(path)

    def pick_target(self):
        path,_=QtWidgets.QFileDialog.getOpenFileName(self,"Select optional target","","CSV (*.csv)")
        if path:
            self.target_edit.setText(path); self.refresh_plots()

    def inspect_dataset(self):
        path=self.input_edit.text().strip()
        if not path:return
        try:
            info=rt.inspect_input(path)
            rate="unknown" if info["sample_hz"] is None else f'{info["sample_hz"]:.2f} Hz'
            self.inspect_label.setText(
                f'Valid dataset — INS: {info["ins_file"]} ({rate}); '
                f'markers: {info["marker_count"]}; odometers: {len(info["odometer_files"])}; '
                f'run: {info["run_start_s"]:.1f}–{info["run_end_s"]:.1f} s')
            self.inspect_label.setStyleSheet("color:#167c3a")
            if not self.output_edit.text():
                self.output_edit.setText(os.path.join(path,"trajectory_output"))
        except Exception as exc:
            self.inspect_label.setText(f"Input validation failed: {exc}")
            self.inspect_label.setStyleSheet("color:#b42318")

    def load_trajectory(self):
        path,_=QtWidgets.QFileDialog.getOpenFileName(self,"Load reconstructed trajectory","","CSV (*.csv)")
        if not path:return
        try:
            self.rec=read_reconstruction(path); self.meta=self._meta_from_rec(self.rec)
            self.metrics=None; self.output_edit.setText(os.path.dirname(path))
            self.refresh_plots(); self.statusBar().showMessage(f"Loaded {path}",6000)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self,"Invalid trajectory",str(exc))

    def run_reconstruction(self):
        input_dir=self.input_edit.text().strip()
        output_dir=self.output_edit.text().strip() or os.path.join(input_dir,"trajectory_output")
        target=self.target_edit.text().strip()
        try:
            rt.inspect_input(input_dir)
            if target and not os.path.isfile(target):raise ValueError("target CSV does not exist")
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self,"Invalid configuration",str(exc)); return
        config=dict(input=input_dir,output=output_dir,target=target or None,
                    wheel=self.wheel.value(),cpr='auto' if self.cpr.value()==0 else self.cpr.value(),
                    tau=self.tau.value(),step=self.step.value(),
                    heading=self.heading.currentData())
        self.log.clear(); self.summary.clear(); self.run_button.setEnabled(False)
        self.progress.setRange(0,0); self.statusBar().showMessage("Reconstructing…")
        self.worker=ReconWorker(config)
        self.worker.progress.connect(self.append_log)
        self.worker.completed.connect(self.run_completed)
        self.worker.failed.connect(self.run_failed)
        self.worker.start()

    def append_log(self,text):
        self.log.appendPlainText(text)
        bar=self.log.verticalScrollBar(); bar.setValue(bar.maximum())

    def run_completed(self,result):
        self.rec=result["out"]; self.meta=result["meta"]; self.metrics=result["metrics"]
        self.run_button.setEnabled(True); self.progress.setRange(0,1); self.progress.setValue(1)
        self.refresh_plots()
        self.tabs.setCurrentWidget(self.ned_plot)
        self.statusBar().showMessage(f'Completed: {result["path"]}',10000)

    def run_failed(self,trace):
        self.run_button.setEnabled(True); self.progress.setRange(0,1); self.progress.setValue(0)
        self.append_log(trace); self.tabs.setCurrentWidget(self.log)
        self.statusBar().showMessage("Reconstruction failed",10000)
        QtWidgets.QMessageBox.critical(self,"Reconstruction failed",trace[-3000:])

    def _meta_from_rec(self,rec):
        return dict(lat0=float(rec.Latitude.iloc[0]),lon0=float(rec.Longitude.iloc[0]),
                    h0=float(rec.Altitude_m.iloc[0]),Nm=np.array([]),Em=np.array([]))

    def _target(self):
        path=self.target_edit.text().strip()
        if not path or self.rec is None:return None,None
        meta=self.meta or self._meta_from_rec(self.rec)
        return rt.load_clean_target(path,meta["lat0"],meta["lon0"],meta["h0"])

    def refresh_plots(self):
        if self.rec is None:return
        rec=self.rec; meta=self.meta or self._meta_from_rec(rec)
        try: chunks,target=self._target()
        except Exception as exc:
            chunks=target=None; self.append_log(f"Target read failed: {exc}")

        self.ned_plot.reset(); ax=self.ned_plot.axes[0]
        if chunks:
            for i,c in enumerate(chunks):ax.plot(c[:,1],c[:,0],color="#f28e2b",lw=1,label="Target" if i==0 else None)
        ax.plot(rec.East_m,rec.North_m,color="#2878b5",lw=.9,label="Reconstructed")
        if len(meta.get("Nm",[])):
            ax.scatter(meta["Em"],meta["Nm"],s=13,c="black",label="Markers",zorder=4)
        ax.scatter(rec.East_m.iloc[0],rec.North_m.iloc[0],c="#169c52",s=35,label="Launcher",zorder=5)
        ax.set_aspect("equal"); ax.set_xlabel("East (m)"); ax.set_ylabel("North (m)")
        ax.set_title("Horizontal NED trajectory"); ax.grid(alpha=.25); ax.legend()
        self.ned_plot.draw()

        self.geo_plot.reset(); ax=self.geo_plot.axes[0]
        if chunks:
            for i,c in enumerate(chunks):
                lat,lon,_=rt.local_to_geodetic(c[:,0],c[:,1],np.zeros(len(c)),
                                               meta["lat0"],meta["lon0"],meta["h0"])
                ax.plot(lon,lat,color="#f28e2b",lw=1,label="Target" if i==0 else None)
        ax.plot(rec.Longitude,rec.Latitude,color="#2878b5",lw=.9,label="Reconstructed")
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude"); ax.set_title("Geodetic trajectory")
        ax.set_aspect(1/max(np.cos(np.radians(rec.Latitude.mean())),.1))
        ax.grid(alpha=.25); ax.legend(); self.geo_plot.draw()

        self.alt_plot.reset(); a1,a2=self.alt_plot.axes
        rd=trajectory_distance_km(rec)
        a1.plot(rd,rec.Altitude_m,color="#2878b5",lw=1,label="Reconstructed")
        a1.set_ylabel("Altitude (m)"); a1.grid(alpha=.25); a1.legend()
        if target is not None and target.attrs.get("target_kind")=="geodetic":
            tn,te,_=rt.geodetic_to_ned(target.lat,target.lon,target.alt,
                                       meta["lat0"],meta["lon0"],meta["h0"])
            td=np.r_[0,np.cumsum(np.hypot(np.diff(tn),np.diff(te)))]/1000
            a1.plot(td,target.alt,color="#f28e2b",lw=.9,label="Target"); a1.legend()
            interp=np.interp(rd,td,target.alt); residual=rec.Altitude_m.to_numpy()-interp
            a2.plot(rd,residual,color="#d64b40",lw=.8)
            a2.set_title(f"Residual RMS {np.sqrt(np.mean(residual**2)):.2f} m")
        else:
            a2.text(.5,.5,"Vertical target comparison unavailable or intentionally omitted",
                    ha="center",va="center",transform=a2.transAxes)
        a2.axhline(0,color="black",lw=.6); a2.set_ylabel("Gen − target (m)")
        a2.set_xlabel("Along-track distance (km)"); a2.grid(alpha=.25)
        self.alt_plot.draw(); self._update_summary()

    def _update_summary(self):
        if self.rec is None:return
        step=np.hypot(np.diff(self.rec.North_m),np.diff(self.rec.East_m))
        lines=[
            f"Rows: {len(self.rec):,}",
            f"Horizontal length: {step.sum()/1000:.3f} km",
            f"Median output spacing: {np.median(step):.3f} m",
            f"Time range: {self.rec.Time_s.iloc[0]:.3f}–{self.rec.Time_s.iloc[-1]:.3f} s",
            f"Altitude range: {self.rec.Altitude_m.min():.3f}–{self.rec.Altitude_m.max():.3f} m",
            f"Finite values: {np.isfinite(self.rec.select_dtypes('number').to_numpy()).all()}",
        ]
        if self.metrics:
            lines += ["","Horizontal cross-track metrics:",
                      f"  Mean: {self.metrics['mean']:.3f} m",
                      f"  Median: {self.metrics['median']:.3f} m",
                      f"  RMS: {self.metrics['rms']:.3f} m",
                      f"  P95: {self.metrics['p95']:.3f} m",
                      f"  Maximum: {self.metrics['maximum']:.3f} m"]
        self.summary.setPlainText("\n".join(lines))


def main():
    app=QtWidgets.QApplication(sys.argv)
    app.setApplicationName("ILI Trajectory Reconstruction Studio")
    window=MainWindow(); window.show()
    sys.exit(app.exec())


if __name__=="__main__":
    main()
