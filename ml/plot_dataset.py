"""Pictures of what the Daphnet dataset holds (all sensors, labels, freezes).

    ml/.venv/Scripts/python ml/plot_dataset.py

Writes PNGs to ml/results/dataset/:
  1_runs_timeline.png     every run as a strip: not in experiment / walking / freeze
  2_all_sensors.png       20 s around one freeze onset, all 9 channels (ankle, thigh, trunk x 3 axes)
  3_freeze_episodes.png   episodes per patient and how long freezes last
  4_spectrum.png          average spectrum of the ankle vertical axis, walking vs freeze
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np

from daphnet import ML_DIR, FS, run_files
from features import WIN

OUT = ML_DIR / "results" / "dataset"
C_WALK, C_FRZ, C_OFF = "#257de0", "#f47230", "#d5d8dc"
SENSORS = ("Ankle / shank (we use this)", "Thigh", "Trunk")
AXES = ("forward", "vertical", "lateral")
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})


def load_all():
    runs = []
    for f in run_files():
        d = np.loadtxt(f)
        runs.append(dict(name=f.stem, subject=int(f.stem[1:3]), acc=d[:, 1:10], label=d[:, 10].astype(int)))
    return runs


def spans(mask):
    on = np.concatenate(([False], mask, [False])).astype(np.int8)
    e = np.flatnonzero(np.diff(on))
    return list(zip(e[::2], e[1::2]))


def timeline(runs):
    fig, ax = plt.subplots(figsize=(12, 6.5))
    for i, r in enumerate(runs):
        lab = r["label"]
        for v, c in ((0, C_OFF), (1, C_WALK), (2, C_FRZ)):
            for a, b in spans(lab == v):
                ax.barh(i, (b - a) / FS / 60, left=a / FS / 60, color=c, height=0.7, linewidth=0)
        n = len(spans(lab == 2))
        ax.text(len(lab) / FS / 60 + 0.3, i, f"{n} freezes", va="center", fontsize=8, color="#555")
    ax.set_yticks(range(len(runs)), [r["name"] for r in runs])
    ax.invert_yaxis()
    ax.set_xlabel("minutes")
    ax.set_title("Daphnet: every recording run, sample by sample (labels by clinicians)", loc="left", pad=28)
    ax.legend(handles=[Patch(color=C_OFF, label="0  not in experiment (dropped)"), Patch(color=C_WALK, label="1  no freeze"),
                       Patch(color=C_FRZ, label="2  freeze")], loc="lower right", bbox_to_anchor=(1, 1.0), ncol=3, frameon=False)
    return fig


def all_sensors(runs):
    r = next(r for r in runs if r["name"] == "S03R01")
    lab = r["label"]
    onsets = np.flatnonzero((lab[1:] == 2) & (lab[:-1] == 1)) + 1
    o = next(o for o in onsets if (lab[o - 8 * FS:o] == 1).all() and (lab[o:o + 6 * FS] == 2).all())
    a, b = o - 10 * FS, o + 10 * FS
    t = (np.arange(a, b) - o) / FS
    fig, axs = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
    for s, ax in enumerate(axs):
        for fa, fb in spans(lab[a:b] == 2):
            ax.axvspan(t[fa], t[min(fb, len(t) - 1)], color=C_FRZ, alpha=0.15, linewidth=0)
        for k, (ls, c) in enumerate((("-", "#1b64be"), ("-", "#00a888"), ("-", "#6a4ce2"))):
            ax.plot(t, r["acc"][a:b, 3 * s + k], ls, color=c, lw=1, label=AXES[k])
        ax.set_title(SENSORS[s], loc="left", fontsize=10, fontweight="bold" if s == 0 else "normal")
        ax.set_ylabel("mg")
    axs[0].legend(ncol=3, frameon=False, loc="upper left", bbox_to_anchor=(0.35, 1.25))
    axs[-1].set_xlabel("seconds from freeze onset (shaded = labelled freeze)")
    fig.suptitle("What one freeze looks like on all three sensors (S03R01)", x=0.01, ha="left")
    fig.tight_layout()
    return fig


def episodes_fig(runs):
    per, durs = {}, []
    for r in runs:
        sp = spans(r["label"] == 2)
        per[r["subject"]] = per.get(r["subject"], 0) + len(sp)
        durs += [(b - a) / FS for a, b in sp]
    durs = np.array(durs)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.2))
    ks = sorted(per)
    a1.bar([f"S{k:02d}" for k in ks], [per[k] for k in ks], color=C_FRZ, width=0.6)
    for i, k in enumerate(ks):
        a1.text(i, per[k] + 0.5, per[k], ha="center", fontsize=9)
    a1.set_title(f"Freeze episodes per patient ({len(durs)} in total)", loc="left")
    a2.hist(durs.clip(max=60), bins=np.arange(0, 62, 2), color=C_FRZ, edgecolor="white")
    a2.axvline(np.median(durs), color="#333", ls="--", lw=1)
    a2.text(np.median(durs) + 1, a2.get_ylim()[1] * 0.9, f"median {np.median(durs):.1f} s", fontsize=9)
    a2.set_title("How long freezes last (longer than 60 s shown at 60)", loc="left")
    a2.set_xlabel("seconds")
    fig.tight_layout()
    return fig, len(durs), float(np.median(durs)), float(durs.min()), float(durs.max())


def spectrum_fig(runs):
    f = np.fft.rfftfreq(WIN, 1 / FS)
    acc = {1: [], 2: []}
    for r in runs:
        v, lab = r["acc"][:, 1], r["label"]
        for st in range(0, len(v) - WIN, WIN):
            l = lab[st:st + WIN]
            if (l == l[0]).all() and l[0] in acc:
                x = v[st:st + WIN] - v[st:st + WIN].mean()
                acc[l[0]].append(np.abs(np.fft.rfft(x)) ** 2 / WIN)
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.axvspan(0.5, 3, color=C_WALK, alpha=0.08)
    ax.axvspan(3, 8, color=C_FRZ, alpha=0.08)
    for k, c, n in ((1, C_WALK, "no freeze"), (2, C_FRZ, "freeze")):
        ax.semilogy(f, np.mean(acc[k], 0), color=c, lw=2, label=f"{n} ({len(acc[k])} windows)")
    ax.text(1.75, ax.get_ylim()[1] * 0.5, "loco band", ha="center", color=C_WALK)
    ax.text(5.5, ax.get_ylim()[1] * 0.5, "freeze band", ha="center", color=C_FRZ)
    ax.set_xlim(0, 16)
    ax.set_xlabel("Hz")
    ax.set_ylabel("mean power (log scale)")
    ax.set_title("Ankle vertical axis: where the energy sits, walking vs freezing (2 s windows)", loc="left")
    ax.legend(frameon=False)
    fig.tight_layout()
    return fig


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    runs = load_all()
    n = sum(len(r["label"]) for r in runs)
    print(f"{len(runs)} runs, {len({r['subject'] for r in runs})} patients, {n:,} samples = {n / FS / 3600:.1f} h at {FS} Hz")
    for v, name in ((0, "not in experiment"), (1, "no freeze"), (2, "freeze")):
        k = sum((r["label"] == v).sum() for r in runs)
        print(f"  label {v} {name:18s} {k / FS / 60:6.1f} min  ({100 * k / n:.1f}%)")
    figs = {"1_runs_timeline.png": timeline(runs), "2_all_sensors.png": all_sensors(runs)}
    fe, ne, med, lo, hi = episodes_fig(runs)
    figs["3_freeze_episodes.png"] = fe
    figs["4_spectrum.png"] = spectrum_fig(runs)
    print(f"  {ne} freeze episodes, median {med:.1f} s (shortest {lo:.1f} s, longest {hi:.0f} s)")
    for name, fig in figs.items():
        fig.savefig(OUT / name, dpi=110)
        plt.close(fig)
    print(f"Saved {len(figs)} plots to {OUT}")


if __name__ == "__main__":
    main()
