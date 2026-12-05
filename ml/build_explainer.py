"""Refresh the data inside docs/ml-explainer.html from the real outputs.

    ml/.venv/Scripts/python ml/build_explainer.py

Needs ml/data/processed/daphnet_windows.npz (prepare_daphnet.py) and
ml/results/baseline_fi.csv (baseline_fi.py). Replaces the JSON between the
<script type="application/json" id="data"> tags; the page itself stays offline.
"""
import json
import re

import numpy as np

from daphnet import ML_DIR, RAW_DIR, FS, load_run, experiment_segments
from prepare_daphnet import OUT as DATA
from baseline_fi import RESULTS

PAGE = ML_DIR.parent / "docs" / "ml-explainer.html"
EXAMPLE_RUN = "S03R01"
SPAN_S = 30  # seconds of signal shown around one freeze onset


def example_stretch():
    _, _, t, acc, lab = load_run(RAW_DIR / f"{EXAMPLE_RUN}.txt")
    segs = experiment_segments(lab)
    onsets = np.flatnonzero((lab[1:] == 2) & (lab[:-1] == 1)) + 1
    for o in onsets:
        a, b = o - 12 * FS, o + (SPAN_S - 12) * FS
        inside = any(s <= a and b <= e for s, e in segs)
        walking_before = (lab[a:o] == 1).all()
        if inside and walking_before and (lab[o:b] == 2).sum() > 4 * FS:
            return dict(run=EXAMPLE_RUN, t0_ms=int(t[a]), fs=FS,
                        vert=acc[a:b, 1].round().astype(int).tolist(),
                        fwd=acc[a:b, 0].round().astype(int).tolist(),
                        lat=acc[a:b, 2].round().astype(int).tolist(),
                        label=(lab[a:b] == 2).astype(int).tolist())
    raise RuntimeError("no clean onset found")


def main():
    d = np.load(DATA)
    y, s, fi, lp = d["y"], d["subject"], d["fi"][:, 1], d["logpow"][:, 1]
    subjects = []
    for k in np.unique(s):
        m = s == k
        subjects.append(dict(id=int(k), windows=int(m.sum()), freeze=int(y[m].sum())))

    edges = np.arange(-4, 4.01, 0.25)
    hist = {}
    for name, m in (("nofreeze", y == 0), ("freeze", y == 1)):
        h, _ = np.histogram(np.clip(fi[m], -4, 3.99), edges)
        hist[name] = (h / h.sum()).round(4).tolist()

    rows = []
    with open(RESULTS) as fh:
        head = fh.readline().strip().split(",")
        for line in fh:
            r = dict(zip(head, line.strip().split(",")))
            rows.append({k: (None if v == "nan" else float(v)) for k, v in r.items()})

    data = dict(
        totals=dict(windows=int(len(y)), freeze=int(y.sum()), runs=17, subjects=10),
        subjects=subjects, hist=dict(edges=edges.round(2).tolist(), **hist),
        baseline=rows, example=example_stretch())
    blob = json.dumps(data, separators=(",", ":"))
    html = PAGE.read_text(encoding="utf-8")
    html, n = re.subn(r'(<script type="application/json" id="data">).*?(</script>)',
                      lambda m: m.group(1) + blob + m.group(2), html, flags=re.S)
    assert n == 1, "data tag not found in page"
    PAGE.write_text(html, encoding="utf-8")
    print(f"Updated {PAGE} ({len(blob) // 1024} KB of data)")


if __name__ == "__main__":
    main()
