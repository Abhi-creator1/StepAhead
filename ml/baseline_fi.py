"""Task 5.2: freeze-index baseline, scored leave-one-patient-out (LOPO).

    ml/.venv/Scripts/python ml/baseline_fi.py

The CNN (5.3) has to beat these numbers. For each held-out subject, the thresholds are
picked on the other nine only (no peeking):
    freeze if fi_vert > fi_th  and  logpow_vert > pow_th   (power gate = not standing still)
chosen to maximise sensitivity + specificity on the training subjects' windows.

Reported per subject:
    sens   share of freeze windows flagged
    spec   share of no-freeze windows not flagged
    delay  median seconds from a freeze episode's first labelled sample to the first
           detection inside it, with the 4.3 rule "2 windows in a row over threshold"
    found  freeze episodes with at least one such detection
    on@0   of those, how many already had the detector firing at onset (delay 0): it was
           going off before the freeze, so a low delay here partly reflects false alarms
Subjects 4 and 10 have no freezes, so only specificity applies to them.
Results also go to ml/results/baseline_fi.csv.
"""
import numpy as np

from daphnet import ML_DIR
from prepare_daphnet import OUT as DATA, HOP
from daphnet import FS

VERT = 1
FI_GRID = np.linspace(-3, 3, 61)
POW_GRID = np.linspace(2, 6, 41)
RESULTS = ML_DIR / "results" / "baseline_fi.csv"


def flag(fi, lp, fi_th, pow_th):
    return (fi > fi_th) & (lp > pow_th)


def fit(fi, lp, y):
    """Grid search the thresholds that maximise sens + spec."""
    best = (-1, 0, 0)
    pos, neg = y == 1, y == 0
    for p in POW_GRID:
        gate = lp > p
        # vectorised over fi thresholds
        f = (fi[None, :] > FI_GRID[:, None]) & gate[None, :]
        sens = f[:, pos].mean(1)
        spec = 1 - f[:, neg].mean(1)
        j = sens + spec
        i = int(np.argmax(j))
        if j[i] > best[0]:
            best = (j[i], FI_GRID[i], p)
    return best[1], best[2]


def episodes(d, m):
    """Freeze episodes among the windows selected by m, as arrays of positions into them.

    An episode is a time-contiguous stretch of windows containing any freeze sample, with at
    least one majority-freeze window. Its first window ends on the first freeze sample, so
    t_end of that window is the onset time."""
    run, t = d["run"][m], d["t_end"][m]
    has = d["frz_frac"][m] > 0
    y = d["y"][m]
    step = 1000 * HOP / FS + 5
    eps, cur = [], []
    for k in range(len(t)):
        if has[k] and cur and run[k] == run[k - 1] and t[k] - t[k - 1] <= step:
            cur.append(k)
            continue
        if cur and y[cur].any():
            eps.append(np.array(cur))
        cur = [k] if has[k] else []
    if cur and y[cur].any():
        eps.append(np.array(cur))
    return eps


def main():
    d = dict(np.load(DATA))
    fi, lp, y, s = d["fi"][:, VERT], d["logpow"][:, VERT], d["y"], d["subject"]
    rows = []
    print("subj   fi_th  pow_th   sens   spec  delay_s  found   on@0")
    for k in np.unique(s):
        te = s == k
        fi_th, pow_th = fit(fi[~te], lp[~te], y[~te])
        f = flag(fi[te], lp[te], fi_th, pow_th)
        yt = y[te]
        sens = f[yt == 1].mean() if yt.any() else np.nan
        spec = 1 - f[yt == 0].mean()

        # 2-in-a-row rule over the time-ordered windows of this subject
        f2 = f & np.concatenate(([False], f[:-1]))
        eps = episodes(d, te)
        tt = d["t_end"][te]
        delays, found = [], 0
        for e in eps:
            hits = e[f2[e]]
            if len(hits):
                found += 1
                delays.append((tt[hits[0]] - tt[e[0]]) / 1000)
        delay = float(np.median(delays)) if delays else np.nan
        on0 = sum(x == 0 for x in delays)
        rows.append((k, fi_th, pow_th, sens, spec, delay, found, len(eps), on0))
        print(f" S{k:02d}  {fi_th:6.2f}  {pow_th:6.2f}  {sens:5.2f}  {spec:5.2f}  {delay:7.2f}  {found:3d}/{len(eps):<3d} {on0:3d}")

    r = np.array([row[3:6] for row in rows], dtype=float)
    print(f"\nmean over subjects:  sens {np.nanmean(r[:, 0]):.2f}  spec {np.nanmean(r[:, 1]):.2f}  "
          f"median delay {np.nanmedian(r[:, 2]):.2f} s")
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS, "w") as fh:
        fh.write("subject,fi_th,pow_th,sens,spec,median_delay_s,episodes_found,episodes,on_at_onset\n")
        for row in rows:
            fh.write(",".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in row) + "\n")
    print(f"Saved {RESULTS}")


if __name__ == "__main__":
    main()
