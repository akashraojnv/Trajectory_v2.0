"""Unified converter: produce trajectory-tool inputs in one output folder."""
from __future__ import annotations

import argparse
import math
import os
import re
import struct

HEADER = bytes.fromhex("F1E2D3C4B5A69788796A5B")
HEADER_LEN = 11
SAMPLE_COUNT_SIZE = 8
FRAME_LEN = 32
ODO_BYTE_OFFSET = HEADER_LEN + SAMPLE_COUNT_SIZE + 12
WHEEL_BITS = [1, 2, 4]


def _noop(*_a, **_k):
    pass


def natural_key(name: str):
    m = re.search(r"(\d+)", name)
    return (int(m.group(1)) if m else float("inf"), name.lower())


def find_hex_files(folder: str):
    files = [
        os.path.join(folder, n)
        for n in os.listdir(folder)
        if n.lower().endswith(".hex") and "merged" not in os.path.splitext(n)[0].lower()
    ]
    return sorted(files, key=lambda p: natural_key(os.path.basename(p)))


def iter_odo_bytes(files, on_file=None):
    carry = b""
    pkt = 0
    keep = len(HEADER) - 1
    for fp in files:
        with open(fp, "rb") as fh:
            data = carry + fh.read()
        n = len(data)
        idx = 0
        while True:
            hit = data.find(HEADER, idx)
            if hit == -1:
                carry = data[n - keep :] if n >= keep else data
                break
            if hit + FRAME_LEN > n:
                carry = data[hit:]
                break
            yield pkt, data[hit + ODO_BYTE_OFFSET]
            pkt += 1
            idx = hit + FRAME_LEN
        if on_file:
            on_file(os.path.basename(fp), pkt)


def convert_odo(files, out_dir, diameters_m, magnets, rate_hz, log=print, status=_noop):
    mpc = [math.pi * d / m for d, m in zip(diameters_m, magnets)]
    paths = [os.path.join(out_dir, f"odometer_{w}_data.csv") for w in (1, 2, 3)]
    handles = [open(p, "w", newline="", encoding="utf-8-sig") for p in paths]
    for h in handles:
        h.write("Time_s,Odometer_Count,velocity_mps\n")
        h.write("0.000000,0,\n")

    count = [0, 0, 0]
    last_t = [0.0, 0.0, 0.0]
    prev_bit = [0, 0, 0]
    first = True
    total = len(files)

    def on_file(name, pkt):
        status(f"ODO: parsed {name}  ({pkt:,} frames)")

    status(f"ODO: parsing {total} hex files...")
    for pkt, odo in iter_odo_bytes(files, on_file=on_file):
        t = pkt / rate_hz
        for wi, bit in enumerate(WHEEL_BITS):
            cur = 1 if (odo & bit) else 0
            if not first and prev_bit[wi] == 0 and cur == 1:
                count[wi] += 1
                dt = t - last_t[wi]
                vel = (mpc[wi] / dt) if dt > 0 else ""
                handles[wi].write(f"{t:.6f},{count[wi]},{vel}\n")
                last_t[wi] = t
            prev_bit[wi] = cur
        first = False
    for h in handles:
        h.close()

    log("[ODO] done:")
    for w, c, d, m, mc in zip((1, 2, 3), count, diameters_m, magnets, mpc):
        log(
            f"   wheel{w}: {c:>9,} counts | {d*1000:.1f} mm, {int(m)} magnets | "
            f"{mc:.7f} m/count | ~{c*mc/1000:.2f} km"
        )
    log(
        f"   -> in app.py: diameter={[round(d*1000,1) for d in diameters_m]} mm, "
        f"counts_per_rev={[int(m) for m in magnets]}"
    )


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).strip().lower())


def _pick(cols, *subs):
    norm = {c: _norm(c) for c in cols}
    for sub in subs:
        for c, nc in norm.items():
            if sub == nc:
                return c
    for sub in subs:
        for c, nc in norm.items():
            if sub in nc:
                return c
    return None


def convert_markers(mm_xlsx, out_dir, rate_hz, sheet=None, log=print, status=_noop):
    import pandas as pd

    status("MM: reading workbook...")
    xl = pd.ExcelFile(mm_xlsx)
    sheet = sheet or ("Pipe Tally" if "Pipe Tally" in xl.sheet_names else xl.sheet_names[0])
    df = xl.parse(sheet, header=0)
    df.columns = [str(c).strip() for c in df.columns]
    cols = list(df.columns)

    c_abs = _pick(cols, "abssamples", "abssample", "abssamp")
    c_lat = _pick(cols, "latitude", "lat")
    c_lon = _pick(cols, "logitude", "longitude", "long", "lon")
    c_alt = _pick(cols, "altitudem", "altitude", "alt")
    c_abbr = _pick(cols, "featureabbrevation", "abbrevation", "abbreviation")
    if c_abs is None or c_lat is None or c_lon is None:
        raise ValueError(f"markers: missing Abs.Samples/Latitude/Longitude (have: {cols})")

    if c_abbr is not None:
        df = df[df[c_abbr].astype(str).str.strip().str.upper() == "MGNT"]

    abss = pd.to_numeric(df[c_abs], errors="coerce")
    lat = pd.to_numeric(df[c_lat], errors="coerce")
    lon = pd.to_numeric(df[c_lon], errors="coerce")
    alt = pd.to_numeric(df[c_alt], errors="coerce") if c_alt else pd.Series([float("nan")] * len(df))
    mask = abss.notna() & lat.notna() & lon.notna()
    dropped = int((~mask).sum())

    out = pd.DataFrame(
        {
            "Time_s": (abss[mask] / rate_hz),
            "Latitude_deg": lat[mask],
            "Longitude_deg": lon[mask],
            "Altitude_m": alt[mask],
        }
    ).sort_values("Time_s").reset_index(drop=True)
    out.insert(4, "Label", [f"MM-{i+1:03d}" for i in range(len(out))])

    path = os.path.join(out_dir, "gps_magnetic_markers.csv")
    out["Time_s"] = out["Time_s"].map(lambda x: f"{x:.3f}")
    out.to_csv(path, index=False, encoding="utf-8")
    t = pd.to_numeric(out["Time_s"])
    log(f"[MM] {len(out)} markers ({dropped} dropped for blank lat/lon)")
    log(
        f"   Time_s {t.iloc[0]:.0f}..{t.iloc[-1]:.0f} s | "
        f"lat {lat[mask].min():.4f}..{lat[mask].max():.4f} | "
        f"lon {lon[mask].min():.4f}..{lon[mask].max():.4f}"
    )


INS_TARGET = [
    ("time_s", ["times", "time"]),
    ("packet_index", ["packetindex", "packet"]),
    ("acc_x", ["accx"]),
    ("acc_y", ["accy"]),
    ("acc_z", ["accz"]),
    ("gyro_x", ["gyrox"]),
    ("gyro_y", ["gyroy"]),
    ("gyro_z", ["gyroz"]),
    ("d_ang_x", ["dangx", "deltaangx", "angx"]),
    ("d_ang_y", ["dangy", "deltaangy", "angy"]),
    ("d_ang_z", ["dangz", "deltaangz", "angz"]),
    ("d_vel_x", ["dvelx", "deltavelx", "velx"]),
    ("d_vel_y", ["dvely", "deltavely", "vely"]),
    ("d_vel_z", ["dvelz", "deltavelz", "velz"]),
]
INS_HEADER_OUT = ",".join(name for name, _ in INS_TARGET)


def convert_ins_reformat(src_csv, out_dir, log=print, status=_noop):
    out_path = os.path.join(out_dir, "ins_data.csv")
    status("INS: reformatting exported csv...")
    with open(src_csv, "r", encoding="utf-8-sig", newline="") as fi:
        header = fi.readline().rstrip("\r\n")
        src_cols = header.split(",")
        norm = [_norm(c) for c in src_cols]

        def find(subs):
            for s in subs:
                for i, nc in enumerate(norm):
                    if s == nc:
                        return i
            for s in subs:
                for i, nc in enumerate(norm):
                    if s in nc:
                        return i
            return None

        order = []
        for name, subs in INS_TARGET:
            i = find(subs)
            if i is None:
                raise ValueError(f"INS reformat: source column for '{name}' not found in {src_cols}")
            order.append(i)

        n = 0
        with open(out_path, "w", encoding="utf-8", newline="") as fo:
            fo.write(INS_HEADER_OUT + "\n")
            for line in fi:
                line = line.rstrip("\r\n")
                if not line:
                    continue
                f = line.split(",")
                fo.write(",".join(f[i] for i in order) + "\n")
                n += 1
                if n % 2_000_000 == 0:
                    status(f"INS: reformatted {n:,} rows...")
    log(f"[INS] reformatted {n:,} rows -> ins_data.csv")


INLB_FRAME = 98
INLB_SEQ = bytes([0xF1, 0xE2, 0xD3, 0xC4, 0xB5, 0xA6, 0x97, 0x88, 0x79, 0x6A])
_GYRO_W = (1.0 / 1048576.0) * 600.0
_ACC_W = (1.0 / 16384.0) * 600.0 * 0.3048


def convert_ins_from_hex(inlb_hex, out_dir, log=print, status=_noop, chunk=8 * 1024 * 1024):
    out_path = os.path.join(out_dir, "ins_data.csv")
    status("INS: parsing INLB hex...")
    seen = set()
    buf = b""
    row = 0
    with open(inlb_hex, "rb") as fi, open(out_path, "w", encoding="utf-8", newline="") as fo:
        fo.write(INS_HEADER_OUT + "\n")
        while True:
            data = fi.read(chunk)
            if not data:
                break
            buf += data
            idx = 0
            L = len(buf)
            while idx + INLB_FRAME <= L:
                fr = buf[idx : idx + INLB_FRAME]
                if fr[:10] != INLB_SEQ:
                    idx += 1
                    continue
                sc = int.from_bytes(fr[26:34], "little")
                if sc == 0 or sc in seen:
                    idx += INLB_FRAME
                    continue
                blk = fr[54:98]
                if len(blk) == 44 and blk[0:2] == b"\x0E\x02":
                    w = [int.from_bytes(blk[i : i + 2], "little") for i in range(0, 44, 2)]
                    if (sum(w[0:21]) & 0xFFFF) == (w[21] & 0xFFFF):
                        seen.add(sc)
                        gx, gy, gz = struct.unpack("<hhh", blk[2:8])
                        ax, ay, az = struct.unpack("<hhh", blk[8:14])
                        d = [
                            int.from_bytes(blk[18 + i * 4 : 22 + i * 4], "little", signed=True)
                            for i in range(6)
                        ]
                        vals = [
                            row * 0.01,
                            row,
                            ax * _ACC_W,
                            ay * _ACC_W,
                            az * _ACC_W,
                            gx * _GYRO_W,
                            gy * _GYRO_W,
                            gz * _GYRO_W,
                            d[0] / (1 << 33),
                            d[1] / (1 << 33),
                            d[2] / (1 << 33),
                            d[3] / (1 << 27) / 0.3048,
                            d[4] / (1 << 27) / 0.3048,
                            d[5] / (1 << 27) / 0.3048,
                        ]
                        fo.write(",".join(repr(v) for v in vals) + "\n")
                        row += 1
                        if row % 2_000_000 == 0:
                            status(f"INS: parsed {row:,} rows...")
                idx += INLB_FRAME
            buf = buf[idx:]
    log(f"[INS] parsed {row:,} rows from hex -> ins_data.csv")


def parse_triplet(raw, label, n=3):
    parts = [p.strip() for p in str(raw).replace(";", ",").split(",") if p.strip() != ""]
    if len(parts) == 1:
        parts = parts * n
    if len(parts) != n:
        raise ValueError(f"{label}: expected 1 or {n} values, got {len(parts)} ({raw!r})")
    try:
        return [float(p) for p in parts]
    except ValueError as exc:
        raise ValueError(f"{label}: values must be numbers ({raw!r})") from exc


def run_pipeline(p, log=print, status=_noop):
    out_dir = os.path.abspath(p["out_dir"])
    os.makedirs(out_dir, exist_ok=True)
    steps = p["steps"]
    rate = p["rate"]
    log(f"Output folder: {out_dir}")
    log(f"Steps: {', '.join(steps)} | rate {rate:g} Hz\n")

    if "odo" in steps:
        files = find_hex_files(p["odo_dir"])
        if not files:
            raise FileNotFoundError(f"No *.hex in {p['odo_dir']}")
        log(f"[ODO] {len(files)} hex files in {p['odo_dir']}")
        convert_odo(files, out_dir, p["diameters_m"], p["magnets"], rate, log, status)

    if "mm" in steps:
        if not p.get("mm_xlsx") or not os.path.exists(p["mm_xlsx"]):
            raise FileNotFoundError("Marker workbook (.xlsx) not found")
        convert_markers(p["mm_xlsx"], out_dir, rate, log=log, status=status)

    if "ins" in steps:
        if p.get("ins_csv") and os.path.exists(p["ins_csv"]):
            convert_ins_reformat(p["ins_csv"], out_dir, log=log, status=status)
        elif p.get("inlb_hex") and os.path.exists(p["inlb_hex"]):
            convert_ins_from_hex(p["inlb_hex"], out_dir, log=log, status=status)
        else:
            raise FileNotFoundError("INS: provide an exported ins_data.csv or an INLB hex")

    status("Done.")
    log(f"\nAll requested steps complete. Point app.py at:\n  {out_dir}")


def run_cli():
    ap = argparse.ArgumentParser(description="Unified converter: ODO + MM + INS -> app inputs")
    ap.add_argument("--steps", default="all", help="comma list of: odo,mm,ins (default all)")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--odo-dir", default=os.getcwd())
    ap.add_argument("--mm-xlsx", default=None)
    ap.add_argument("--ins-csv", default=None)
    ap.add_argument("--inlb-hex", default=None)
    ap.add_argument("--diameter", default=None, help="wheel diameter mm (one value or 3 comma-sep)")
    ap.add_argument("--magnets", default=None, help="magnets per wheel (one value or 3 comma-sep)")
    ap.add_argument("--rate", type=float, default=2000.0)
    args = ap.parse_args()
    steps = ["odo", "mm", "ins"] if args.steps.strip().lower() == "all" else [
        s.strip().lower() for s in args.steps.split(",") if s.strip()
    ]
    p = {
        "steps": steps,
        "out_dir": args.out_dir,
        "rate": args.rate,
        "odo_dir": os.path.abspath(args.odo_dir),
        "mm_xlsx": os.path.abspath(args.mm_xlsx) if args.mm_xlsx else None,
        "ins_csv": os.path.abspath(args.ins_csv) if args.ins_csv else None,
        "inlb_hex": os.path.abspath(args.inlb_hex) if args.inlb_hex else None,
    }
    if "odo" in steps:
        dia = args.diameter or input("Wheel diameter mm (1 or 3 comma-sep): ").strip()
        mag = args.magnets or input("Magnets per wheel (1 or 3 comma-sep): ").strip()
        p["diameters_m"] = [d / 1000.0 for d in parse_triplet(dia, "diameter")]
        p["magnets"] = parse_triplet(mag, "magnets")
    run_pipeline(p)


if __name__ == "__main__":
    run_cli()
