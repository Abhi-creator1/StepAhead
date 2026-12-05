"""Daphnet Freezing of Gait dataset: loading and constants (task 5.1).

Raw files: ml/data/raw/daphnet/dataset_fog_release/dataset/SxxRyy.txt, space separated,
64 Hz, 11 columns:
    0 time (ms)
    1-3  ankle  acc: forward, vertical, lateral (mg)   <- the only ones we keep
    4-6  thigh  acc
    7-9  trunk  acc
    10   label: 0 = not part of the experiment, 1 = no freeze, 2 = freeze

The "ankle" sensor sits on the shank just above the ankle, which matches our shin node.
Vertical reads about +1000 mg when standing (gravity reaction, up is positive).
Subjects 4 and 10 have no freeze episodes.
"""
from pathlib import Path
import re

import numpy as np

FS = 64  # Hz
ML_DIR = Path(__file__).resolve().parent
RAW_DIR = ML_DIR / "data" / "raw" / "daphnet" / "dataset_fog_release" / "dataset"
URL = "https://archive.ics.uci.edu/static/public/245/daphnet+freezing+of+gait.zip"

AXES = ("fwd", "vert", "lat")  # order of the 3 channels everywhere in ml/


def run_files(raw_dir=RAW_DIR):
    files = sorted(Path(raw_dir).glob("S*R*.txt"))
    if not files:
        raise FileNotFoundError(
            f"No Daphnet files in {raw_dir}. Download {URL} and unzip it into "
            f"{ML_DIR / 'data' / 'raw' / 'daphnet'}")
    return files


def load_run(path):
    """Return (subject, run, t_ms, acc[N,3] in mg as fwd/vert/lat, label[N] with 0/1/2)."""
    m = re.match(r"S(\d+)R(\d+)", Path(path).stem)
    subject, run = int(m.group(1)), int(m.group(2))
    d = np.loadtxt(path, dtype=np.float64)
    return subject, run, d[:, 0].astype(np.int64), d[:, 1:4].astype(np.float32), d[:, 10].astype(np.int8)


def experiment_segments(label):
    """(start, end) index pairs of contiguous stretches where label != 0 (end exclusive).

    Windows are cut inside these only, so no window spans a non-experiment gap."""
    on = np.concatenate(([False], label != 0, [False]))
    edges = np.flatnonzero(np.diff(on.astype(np.int8)))
    return list(zip(edges[::2], edges[1::2]))
