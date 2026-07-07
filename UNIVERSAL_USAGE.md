# Universal trajectory reconstruction

Both scripts now discover input files from their CSV columns instead of requiring
specific filenames.

## Required input content

One folder must contain:

- one INS CSV with time, three accelerometer axes, and either three angular
  increment axes or three gyro-rate axes;
- one marker CSV with time, latitude, longitude, and altitude;
- one or more odometer CSVs with time and cumulative count/tick/pulse columns.

Extra trajectory CSVs may coexist in the folder. Duplicate marker records at the
same timestamp are consolidated when their positions agree within 0.25 m.

## CLI

Validate a folder without running:

```powershell
python reconstruct_trajectory.py --input PATH --inspect
```

Run with automatic encoder selection:

```powershell
python reconstruct_trajectory.py --input PATH --outdir OUTPUT --plot
```

Optional target files may contain either latitude/longitude/altitude or
North/East NED columns. NED targets are scored horizontally; their Down column
is not used for altitude comparison.

## GUI

```powershell
python trajectory_studio_port/qt_app.py
```

(`trajectory_gui.py` is the legacy matplotlib GUI and is kept only for reference.)

The GUI provides:

- input validation and discovered-file summary;
- separate input, output, and optional target selection;
- automatic or manual encoder counts/revolution;
- NED and latitude/longitude overlays;
- altitude comparison only for compatible geodetic targets;
- cross-track metrics, structural summary, logs, and persistent paths.
