"""Task 5.3: train the 1D-CNN freeze detector on Daphnet.

    ml/.venv/Scripts/python ml/train_cnn.py            # LOPO score (10 folds) + final model
    ml/.venv/Scripts/python ml/train_cnn.py --final    # only the final model on all 10 patients
    ml/.venv/Scripts/python ml/train_cnn.py --folds 3 5 --epochs 3   # quick check

Model (per the checklist): 3 Conv1D layers (16, 32, 32 filters), global average pooling,
one dense layer, with the freeze index as an extra input. Class weights for the rare freeze class.

Inputs, exactly as the ESP32 must prepare them (also written to models/fog_cnn_config.json):
    x     [128,3]  one 2 s window, fwd/vert/lat in mg, each axis minus its window mean, / 1000 (g)
    feat  [6]      fi (3 axes) and log10 power (3 axes) from features.py, standardised with the
                   mean/std stored in the config
Output: freeze probability (sigmoid).

Scoring is leave-one-patient-out, like baseline_fi.py, so the numbers compare directly:
the decision threshold is picked on the nine training patients (max sensitivity + specificity),
and the checklist's trigger (p > 0.8) is also reported.
Results: results/cnn_lopo.csv. Final model: models/fog_cnn.keras (git-ignored) + config json.
"""
import argparse
import json
import os
import time

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
import numpy as np
import tensorflow as tf

from daphnet import ML_DIR, FS
from prepare_daphnet import OUT as DATA, HOP
from baseline_fi import episodes, RESULTS as BASE_CSV

MODELS = ML_DIR / "models"
RESULTS = ML_DIR / "results" / "cnn_lopo.csv"
CURVES_LOPO = ML_DIR / "results" / "cnn_lopo_curves.png"
CURVES_FINAL = ML_DIR / "results" / "cnn_final_curves.png"
SCALE_MG = 1000.0
TRIGGER = 0.8
SEED = 7


def prep_x(X):
    """[N,128,3] mg -> [N,128,3] float32: window mean removed per axis, in g."""
    return ((X - X.mean(axis=1, keepdims=True)) / SCALE_MG).astype(np.float32)


def raw_feat(d):
    return np.concatenate([d["fi"], d["logpow"]], axis=1).astype(np.float32)


def augment(x, rng):
    """Small random 3D rotation (up to ~15 deg) and gain (0.9-1.1) per window, so the model
    tolerates our mount sitting slightly differently from Daphnet's."""
    n = len(x)
    ang = rng.normal(0, np.deg2rad(8), size=(n, 3)).clip(-0.26, 0.26)
    cx, cy, cz = np.cos(ang).T
    sx, sy, sz = np.sin(ang).T
    R = np.empty((n, 3, 3), np.float32)
    R[:, 0] = np.stack([cy * cz, -cy * sz, sy], 1)
    R[:, 1] = np.stack([sx * sy * cz + cx * sz, -sx * sy * sz + cx * cz, -sx * cy], 1)
    R[:, 2] = np.stack([-cx * sy * cz + sx * sz, cx * sy * sz + sx * cz, cx * cy], 1)
    g = rng.uniform(0.9, 1.1, size=(n, 1, 1)).astype(np.float32)
    return np.einsum("ntc,ndc->ntd", x, R) * g


def build_model():
    xi = tf.keras.Input((128, 3), name="x")
    fi = tf.keras.Input((6,), name="feat")
    h = xi
    for filters, k in ((16, 7), (32, 5), (32, 5)):
        h = tf.keras.layers.Conv1D(filters, k, padding="same", use_bias=False)(h)
        h = tf.keras.layers.BatchNormalization()(h)
        h = tf.keras.layers.ReLU()(h)
        h = tf.keras.layers.MaxPooling1D(2)(h)
    h = tf.keras.layers.GlobalAveragePooling1D()(h)
    h = tf.keras.layers.Concatenate()([h, fi])
    h = tf.keras.layers.Dense(32, activation="relu")(h)
    h = tf.keras.layers.Dropout(0.3)(h)
    out = tf.keras.layers.Dense(1, activation="sigmoid", name="p")(h)
    m = tf.keras.Model([xi, fi], out)
    m.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss="binary_crossentropy",
              metrics=[tf.keras.metrics.AUC(name="auc")])
    return m


def train(x, f, y, epochs, seed, val=None, tag=""):
    """Returns (model, history). history: one dict per epoch with the training loss/AUC and,
    when val=(x, f, y) is given (the held-out patient), its loss/AUC too. Printed as it goes."""
    tf.keras.utils.set_random_seed(seed)
    rng = np.random.default_rng(seed)
    n1 = max(1, int(y.sum()))
    cw = {0: len(y) / (2 * (len(y) - n1)), 1: len(y) / (2 * n1)}
    m = build_model()
    sched = tf.keras.optimizers.schedules.CosineDecay(1e-3, epochs * int(np.ceil(len(y) / 256)))
    m.optimizer.learning_rate = sched
    hist = []
    for ep in range(epochs):
        t0 = time.time()
        xa = augment(x, rng)
        h = m.fit({"x": xa, "feat": f}, y, batch_size=256, epochs=1, class_weight=cw, verbose=0, shuffle=True)
        row = dict(epoch=ep + 1, loss=h.history["loss"][0], auc=h.history["auc"][0])
        msg = f"  {tag}epoch {ep + 1:2d}/{epochs}  loss {row['loss']:.4f}  auc {row['auc']:.4f}"
        if val is not None and val[2].any():
            vl, va = m.evaluate({"x": val[0], "feat": val[1]}, val[2], batch_size=2048, verbose=0)
            row.update(val_loss=vl, val_auc=va)
            msg += f"  | held-out patient: loss {vl:.4f}  auc {va:.4f}"
        hist.append(row)
        print(f"{msg}  ({time.time() - t0:.0f} s)", flush=True)
    return m, hist


def save_curves(hists, path, title):
    """hists: {label: history}. One panel for loss, one for AUC; solid = training,
    dashed = held-out patient."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(11, 4))
    for i, (label, h) in enumerate(hists.items()):
        c = plt.cm.tab10(i % 10)
        ep = [r["epoch"] for r in h]
        for ax, k in zip(axs, ("loss", "auc")):
            ax.plot(ep, [r[k] for r in h], color=c, lw=1.8, label=f"{label} train")
            if "val_" + k in h[0]:
                ax.plot(ep, [r["val_" + k] for r in h], color=c, lw=1.8, ls="--", label=f"{label} held-out")
    for ax, k in zip(axs, ("Loss (weighted binary cross-entropy)", "AUC")):
        ax.set_title(k)
        ax.set_xlabel("epoch")
        ax.grid(alpha=.3)
    axs[1].legend(fontsize=7, ncol=2 if len(hists) > 3 else 1)
    fig.suptitle(title)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    print(f"Saved training curves: {path}")


def predict(m, x, f):
    return m.predict({"x": x, "feat": f}, batch_size=2048, verbose=0).ravel()


def best_threshold(p, y):
    grid = np.linspace(0.05, 0.95, 91)
    f = p[None, :] > grid[:, None]
    j = f[:, y == 1].mean(1) + 1 - f[:, y == 0].mean(1)
    return float(grid[int(np.argmax(j))])


def score(d, te, p, th):
    """sens, spec, median delay (2-in-a-row rule), episodes found, total, already-on-at-onset."""
    y = d["y"][te]
    f = p > th
    sens = f[y == 1].mean() if y.any() else np.nan
    spec = 1 - f[y == 0].mean()
    f2 = f & np.concatenate(([False], f[:-1]))
    tt = d["t_end"][te]
    delays = []
    eps = episodes(d, te)
    for e in eps:
        hits = e[f2[e]]
        if len(hits):
            delays.append((tt[hits[0]] - tt[e[0]]) / 1000)
    return (sens, spec, float(np.median(delays)) if delays else np.nan, len(delays), len(eps),
            sum(x == 0 for x in delays))


HEAD = "subj   th    sens  spec  delay  found  on@0 |  @0.8: sens  spec  delay   (fold time)"


def lopo(d, x, F, folds, epochs):
    rows, hists = [], {}
    for k in folds:
        t0 = time.time()
        te = d["subject"] == k
        tr = ~te
        mu, sd = F[tr].mean(0), F[tr].std(0) + 1e-6
        print(f"\nFold: patient S{k:02d} held out, training on the other {len(np.unique(d['subject'][tr]))}", flush=True)
        # the held-out curves are for watching only: nothing (epochs, threshold) is picked from them
        m, hists[f"S{k:02d}"] = train(x[tr], (F[tr] - mu) / sd, d["y"][tr], epochs, SEED + k,
                                      val=(x[te], (F[te] - mu) / sd, d["y"][te]))
        p_tr = predict(m, x[tr], (F[tr] - mu) / sd)
        th = best_threshold(p_tr, d["y"][tr])
        p = predict(m, x[te], (F[te] - mu) / sd)
        a = score(d, te, p, th)
        b = score(d, te, p, TRIGGER)
        rows.append((k, th, *a, *b[:3]))
        print(HEAD)
        print(f" S{k:02d}  {th:.2f}  {a[0]:5.2f} {a[1]:5.2f} {a[2]:5.2f}  {a[3]:3d}/{a[4]:<3d} {a[5]:3d}  |"
              f"        {b[0]:5.2f} {b[1]:5.2f} {b[2]:5.2f}   ({time.time() - t0:.0f} s)", flush=True)
    print("\nAll folds\n" + HEAD)
    for r in rows:
        print(f" S{r[0]:02d}  {r[1]:.2f}  {r[2]:5.2f} {r[3]:5.2f} {r[4]:5.2f}  {r[5]:3d}/{r[6]:<3d} {r[7]:3d}  |"
              f"        {r[8]:5.2f} {r[9]:5.2f} {r[10]:5.2f}")
    save_curves(hists, CURVES_LOPO, "1D-CNN, leave-one-patient-out: training (solid) vs held-out patient (dashed)")
    return rows


def compare(rows):
    r = np.array([row[2:5] for row in rows], float)
    r8 = np.array([row[8:11] for row in rows], float)
    print(f"\nCNN  (threshold from training patients): sens {np.nanmean(r[:, 0]):.2f}  spec {np.nanmean(r[:, 1]):.2f}  "
          f"median delay {np.nanmedian(r[:, 2]):.2f} s")
    print(f"CNN  (trigger p > {TRIGGER}):                 sens {np.nanmean(r8[:, 0]):.2f}  spec {np.nanmean(r8[:, 1]):.2f}  "
          f"median delay {np.nanmedian(r8[:, 2]):.2f} s")
    if BASE_CSV.exists():
        b = np.genfromtxt(BASE_CSV, delimiter=",", names=True)
        keep = np.isin(b["subject"], [row[0] for row in rows])
        print(f"Freeze-index baseline, same patients:      sens {np.nanmean(b['sens'][keep]):.2f}  "
              f"spec {np.nanmean(b['spec'][keep]):.2f}")


def save_rows(rows):
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS, "w") as fh:
        fh.write("subject,threshold,sens,spec,median_delay_s,episodes_found,episodes,on_at_onset,"
                 "sens_at_0.8,spec_at_0.8,median_delay_at_0.8\n")
        for row in rows:
            fh.write(",".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in row) + "\n")
    print(f"Saved {RESULTS}")


def final(d, x, F, epochs):
    print("\nTraining the final model on all 10 patients ...", flush=True)
    mu, sd = F.mean(0), F.std(0) + 1e-6
    m, hist = train(x, (F - mu) / sd, d["y"], epochs, SEED)
    save_curves({"final": hist}, CURVES_FINAL, "1D-CNN final model, all 10 Daphnet patients (training only)")
    th = best_threshold(predict(m, x, (F - mu) / sd), d["y"])
    MODELS.mkdir(parents=True, exist_ok=True)
    m.save(MODELS / "fog_cnn.keras")
    cfg = dict(input_x=dict(shape=[128, 3], axes=["fwd", "vert", "lat"], units="mg",
                            preprocess="subtract per-axis window mean, divide by 1000"),
               input_feat=dict(order=["fi_fwd", "fi_vert", "fi_lat", "logpow_fwd", "logpow_vert", "logpow_lat"],
                               definition="ml/features.py", mean=mu.round(6).tolist(), std=sd.round(6).tolist()),
               fs_hz=FS, hop_samples=HOP, train_threshold=th, trigger_on=TRIGGER, trigger_off=0.3,
               params=int(m.count_params()), epochs=epochs, data="Daphnet, all 10 patients")
    (MODELS / "fog_cnn_config.json").write_text(json.dumps(cfg, indent=2))
    print(f"Saved {MODELS / 'fog_cnn.keras'} ({m.count_params()} parameters) and fog_cnn_config.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folds", type=int, nargs="*", help="patients to hold out (default: all 10)")
    ap.add_argument("--epochs", type=int, default=15)
    ap.add_argument("--final", action="store_true", help="only train the final model")
    ap.add_argument("--no-final", action="store_true", help="skip the final model")
    a = ap.parse_args()

    d = dict(np.load(DATA))
    x, F = prep_x(d["X"]), raw_feat(d)
    if not a.final:
        folds = a.folds or sorted(np.unique(d["subject"]).tolist())
        rows = lopo(d, x, F, folds, a.epochs)
        compare(rows)
        if not a.folds:
            save_rows(rows)
    if not a.no_final and not a.folds:
        final(d, x, F, a.epochs)


if __name__ == "__main__":
    main()
