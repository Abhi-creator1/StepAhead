"""Tasks 5.1 + 5.2: Daphnet -> 2 s windows ready for training.

    ml/.venv/Scripts/python ml/prepare_daphnet.py

Writes ml/data/processed/daphnet_windows.npz with, per window:
    X        [N,128,3] float32  ankle acc in mg, channels fwd/vert/lat
    y        [N]       int8     1 = freeze (more than half the samples labelled freeze)
    subject  [N]       int8     1-10, use for leave-one-patient-out splits
    run      [N]       int8
    t_end    [N]       int64    timestamp (ms) of the window's last sample: when the
                                ESP32 would have this window
    frz_frac [N]       float32  share of freeze samples in the window
    fi       [N,3]     float32  freeze index per axis (features.py), extra model input
    logpow   [N,3]     float32  log10 loco+freeze band power per axis

Windows: 128 samples, hop 16 (0.25 s at 64 Hz), only inside stretches labelled 1 or 2,
never across a label-0 gap or a run boundary.
"""
from collections import defaultdict

import numpy as np

from daphnet import ML_DIR, load_run, run_files, experiment_segments
from features import WIN, freeze_index

HOP = 16
OUT = ML_DIR / "data" / "processed" / "daphnet_windows.npz"


def windows_for_run(path):
    subject, run, t, acc, lab = load_run(path)
    starts = np.concatenate([np.arange(s, e - WIN + 1, HOP) for s, e in experiment_segments(lab)] or [[]]).astype(int)
    idx = starts[:, None] + np.arange(WIN)
    X = acc[idx]                                  # [n,128,3]
    frac = (lab[idx] == 2).mean(1).astype(np.float32)
    fi, lp = freeze_index(X.transpose(0, 2, 1))   # [n,3] each
    n = len(starts)
    return dict(X=X, y=(frac > 0.5).astype(np.int8), subject=np.full(n, subject, np.int8),
                run=np.full(n, run, np.int8), t_end=t[starts + WIN - 1], frz_frac=frac,
                fi=fi.astype(np.float32), logpow=lp.astype(np.float32))


def main():
    parts = defaultdict(list)
    for f in run_files():
        w = windows_for_run(f)
        for k, v in w.items():
            parts[k].append(v)
        print(f"{f.stem}: {len(w['y']):6d} windows, {int(w['y'].sum()):5d} freeze")
    data = {k: np.concatenate(v) for k, v in parts.items()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, **data)

    y, s = data["y"], data["subject"]
    print(f"\nTotal {len(y)} windows, {int(y.sum())} freeze ({100 * y.mean():.1f}%)")
    print("subject  windows  freeze")
    for k in np.unique(s):
        m = s == k
        print(f"  S{k:02d}   {m.sum():7d}  {int(y[m].sum()):6d}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
