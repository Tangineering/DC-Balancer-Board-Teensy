#!/usr/bin/env python3
"""Generate references/drive_cycles/FTP75_smoothed_50Hz_3.5mps.csv (WQ-067).

WHAT THIS IS.  The smoothed 50 Hz FTP-75 bench cycle of the thesis feedforward
study: the EPA FTP-75 trace (raw t = 0..333 s) scaled to a 3.5 m/s peak,
interpolated linearly at 50 Hz (the Pi's interpolation) and averaged with a
centred 1 s moving average.  The thesis names this file in
modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md section 7.3.1 (D-518 Recommended
Corner Smoothing, D-587 Smoothed Reconciled Cycle), step 1:

    [prof, info] = drive_cycle_profile(drive_feedforward_study_params(), 0.02,
                                       "ma_centered")

This script is a stdlib port of that MATLAB function for the "ma_centered"
method (modeling/src/powertrain/bench_study/drive_cycle_profile.m), so the
file can be regenerated without MATLAB.  Source read: the thesis repository
(read-only), commit 7e55521a54555ff825d1eb0e7ece6a33538b18e8 (2026-11-30).
Parameters of the study (drive_feedforward_study_params.m): cycle t0 = 0 s,
t1 = 333 s, peak 3.5 m/s at 56.7 mph, smoothing window 1 s.  The raw trace is
the committed, sha256-verified references/drive_cycles/ftpcol.txt.

THE ALGORITHM (the MATLAB one).  tq = 0:h:333 with h = 0.02;
lin = interp1(t, v, tq, "linear"); the average is the trapezoidal rule over
the 1 s window on the grid h, kernel [0.5, 1 x 49, 0.5] / 50, applied to the
linear profile padded with 25 samples of its first value before t = 0 and 25 of
its last value after the end.  It is exact for the piecewise-linear stream
because every corner is a whole second, a grid point.

Usage:
    .venv_hil/Scripts/python.exe tools/gen_ftp75_smooth_profile.py --force
    .venv_hil/Scripts/python.exe tools/gen_ftp75_smooth_profile.py --check
"""

import argparse
import hashlib
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
DRIVE_DIR = os.path.join(REPO_ROOT, "references", "drive_cycles")
RAW_PATH = os.path.join(DRIVE_DIR, "ftpcol.txt")
RAW_SHA256 = "9791a45a7fb2415de0bf01948b96e8aeff499bfd63744a8c6ca781ae88826f8a"
OUT_NAME = "FTP75_smoothed_50Hz_3.5mps.csv"
OUT_PATH = os.path.join(DRIVE_DIR, OUT_NAME)
BENCH_CSV = os.path.join(DRIVE_DIR, "UDDS_trimmed_3.5mps.csv")

THESIS_COMMIT = "7e55521a54555ff825d1eb0e7ece6a33538b18e8"
T0_S = 0
T1_S = 333
PEAK_MPH = 56.7
PEAK_MPS = 3.5              # bench_measured().v_cycle_peak (VD-07, D-652)
SCALE_MPH_TO_MPS = PEAK_MPS / PEAK_MPH
H_S = 0.02                  # 50 Hz setpoint stream
WINDOW_S = 1.0
# Thesis step 3 of section 7.3.1: largest difference to UDDS_trimmed_3.5mps.csv.
MAX_DIFF_VS_BENCH_MPS = 0.026
DECIMALS = 6


def read_trace(path=RAW_PATH):
    """[(t, v_mps)] for raw t0..t1, time from 0, speed scaled to the 3.5 m/s peak."""
    with open(path, "rb") as f:
        raw = f.read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != RAW_SHA256:
        raise SystemExit("ftpcol.txt sha256 %s != recorded %s" % (digest, RAW_SHA256))
    rows = []
    for line in raw.decode("ascii").splitlines():
        parts = line.strip().split("\t")
        if len(parts) != 2:
            continue
        try:
            t, mph = float(parts[0]), float(parts[1])
        except ValueError:
            continue
        if T0_S <= t <= T1_S:
            rows.append((t - T0_S, mph * SCALE_MPH_TO_MPS))
    return rows


def smoothed_profile(trace=None, h=H_S, window=WINDOW_S):
    """The "ma_centered" profile [(t, v)] on the grid h (pure; no file access)."""
    if trace is None:
        trace = read_trace()
    n = int(round(window / h))
    per_s = int(round(1.0 / h))
    if abs(n * h - window) > 1e-9 * window or abs(per_s * h - 1.0) > 1e-9 or n % 2:
        raise ValueError("grid must divide 1 s and the window, with an even n")
    last_s = int(round(trace[-1][0]))
    lin = []
    for i in range(last_s * per_s + 1):
        k, r = divmod(i, per_s)
        if k >= last_s:
            lin.append(trace[last_s][1])
        else:
            v0, v1 = trace[k][1], trace[k + 1][1]
            lin.append(v0 + (v1 - v0) * (r / per_s))
    m = n // 2
    x = [lin[0]] * m + lin + [lin[-1]] * m
    out = []
    for i in range(len(lin)):
        s = 0.5 * x[i] + 0.5 * x[i + n]
        for j in range(1, n):
            s += x[i + j]
        out.append((round(i * h, 10), s / n))
    return out


def render_csv(prof):
    lines = ["time_s,v_mps"]
    for t, v in prof:
        lines.append("%.2f,%.*f" % (t, DECIMALS, v))
    return ("\n".join(lines) + "\n").encode("ascii")


def max_diff_vs_bench(prof):
    """Largest |smoothed - bench 1 Hz file| at the 1 Hz grid points of the file."""
    by_t = {}
    for t, v in prof:
        by_t[round(t, 2)] = v
    worst = 0.0
    with open(BENCH_CSV) as f:
        next(f)
        for line in f:
            t, v = line.strip().split(",")
            worst = max(worst, abs(by_t[round(float(t), 2)] - float(v)))
    return worst


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="overwrite %s" % OUT_NAME)
    ap.add_argument("--check", action="store_true",
                    help="verify the committed file equals the generated bytes")
    args = ap.parse_args(argv)
    prof = smoothed_profile()
    data = render_csv(prof)
    worst = max_diff_vs_bench(prof)
    print("rows %d, end %.2f s, peak %.6f m/s, max diff vs bench file %.6f m/s, "
          "sha256 %s" % (len(prof), prof[-1][0], max(v for _, v in prof), worst,
                         hashlib.sha256(data).hexdigest()))
    if abs(prof[-1][0] - T1_S) > 1e-9 or worst > MAX_DIFF_VS_BENCH_MPS:
        print("FAIL: thesis step 3 (end 333 s, max diff <= %g)" % MAX_DIFF_VS_BENCH_MPS)
        return 1
    if args.check:
        with open(OUT_PATH, "rb") as f:
            same = f.read() == data
        print("committed file %s the generated bytes" % ("EQUALS" if same else "DIFFERS FROM"))
        return 0 if same else 1
    if os.path.exists(OUT_PATH) and not args.force:
        print("%s exists; pass --force to overwrite" % OUT_NAME)
        return 1
    with open(OUT_PATH, "wb") as f:
        f.write(data)
    print("wrote %s" % OUT_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
