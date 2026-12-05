# StepAhead: guide for coding agents

Read this first. What is done and what is next lives in the shared **Implementation** checklist (link below): it is live for the whole team.
Claude Code reads it through [CLAUDE.md](CLAUDE.md); other agents read this file directly.

## The project
StepAhead detects **freezing of gait (FoG)** in Parkinson's disease from a shin-worn
accelerometer and gives a rhythmic vibration cue within **1 s**, with **no network**.
It is a weekend hackathon proof-of-concept for the KA:IGNITE 2026 Edge AI challenge (team Wave),
**not a medical device**, and the demo uses mimicked freezes.

Three boards, each with one job:
- **Arduino Nano ESP32, shin node ("the reflex")**: LIS2DH accelerometer at 100 Hz, resampled to 64 Hz,
  2 s windows every 0.25 s, freeze index + int8 1D-CNN (TensorFlow Lite Micro), drives the vibration motor.
  It cues on its own and never waits for the Pi.
- **Raspberry Pi 5 + AI HAT (Hailo-8) + Camera Module 3 ("the brain")**: Wi-Fi hotspot, receives UDP from
  the shin, pose model on the Hailo, fusion (confirm / cancel), episode log, offline dashboard.
- **Arduino Uno R4, base station ("the alarm")**: LCD, metronome speaker, "false alarm" button,
  on USB serial to the Pi.

Message formats are in [docs/protocol.md](docs/protocol.md).

Tiers: **Core** first; **Plus** (camera fusion, threshold personalisation) only once Core works;
**Stretch** goes on slides only, or is simulated and declared as such. Cut rule: anything blocked for
45 minutes falls back to the simpler version.

## Team and tracks
| Track | Owner | Folders |
|---|---|---|
| Arduino: shin node + Uno base | Piyush | `firmware/shin`, `firmware/base` |
| Pi + Git | Abhishek | `pi/` |
| ML | Shubham | `ml/` |

Stay in your own track's folder. Do not rewrite another track's files. If something there needs
to change, say so to the user so they can tell its owner.

## Source of truth
- Task list, ticks and notes (live, shared): the **Implementation** checklist
  (https://claude.ai/artifact/Ht18FxRxKHkwg6sLTPq6Tj). Ticks and notes are stored in the artifact's database
  (collections `ticks`, `notes`, `checkpoints`, keyed by task id such as `5.2`; a note is `{text, by}`, a tick `{by, at}`).
  `docs/implementation.html` is an old snapshot of the page. Don't rely on it for status.
- Project overview (problem, architecture, demo plan): https://claude.ai/artifact/JgZiENAaojfw2zULZg7SVr
- Task ids like `5.2` or `4.3` refer to that checklist. Use them in commits.

## Hard rules
- **Offline at the demo.** No cloud APIs, no CDNs, no web fonts in anything that runs on the devices or the dashboard.
- **Units are mg** (1 g = 1000 mg) everywhere, matching Daphnet. 64 Hz, 128-sample windows, 16-sample hop.
- **Axes follow Daphnet**: channel order forward, vertical, lateral; vertical is about +1000 mg standing.
  Map the LIS2DH axes with `ml/axis_map.py`.
- **The freeze index is defined once**, in `ml/features.py`. The ESP32 firmware (4.3) must compute it identically
  (window, mean removal, |FFT|²/128, bands 0.5–3 and 3–8 Hz, `ln` ratio, `log10` power), or the thresholds don't carry over.
- **Pins** come from the pin map (task 2.1): one `pins.h` per sketch, and no pin numbers hard-coded anywhere else.
- **Camera frames stay in memory** and are never saved. Only team members appear on camera unless someone agrees.
- **Never commit** `ml/.venv/`, `data/raw/`, `data/processed/`, models (`*.tflite`, `*.h5`, `*.keras`) or secrets.
- Credit every reused dataset, model, library and AI-written piece in [CREDITS.md](CREDITS.md).

## ML track (`ml/`)
Python 3.12 or 3.13 venv in `ml/.venv`; pinned packages in `ml/requirements.txt`.

| File | What it does |
|---|---|
| `daphnet.py` | Loads one Daphnet run (shank axes in mg + label 0/1/2), finds experiment stretches |
| `features.py` | Freeze index and band power: the reference the firmware must match |
| `prepare_daphnet.py` | 5.1 + 5.2: windows, labels, patient ids, freeze-index features → `data/processed/daphnet_windows.npz` |
| `baseline_fi.py` | Leave-one-patient-out score of the freeze-index detector → `results/baseline_fi.csv` |
| `axis_map.py` | LIS2DH x/y/z → Daphnet fwd/vert/lat (placeholder until the shin mount, 3.7) |
| `build_explainer.py` | Re-embeds real numbers into `docs/ml-explainer.html` |

Commands, from the repo root (Windows; on Linux or macOS use `ml/.venv/bin/python`):
```bash
py -3.12 -m venv ml/.venv && ml/.venv/Scripts/python -m pip install -r ml/requirements.txt
mkdir -p ml/data/raw && curl -L -o ml/data/raw/daphnet.zip "https://archive.ics.uci.edu/static/public/245/daphnet+freezing+of+gait.zip" && unzip -o ml/data/raw/daphnet.zip -d ml/data/raw/daphnet
ml/.venv/Scripts/python ml/prepare_daphnet.py    # ~15 s
ml/.venv/Scripts/python ml/baseline_fi.py        # ~15 s
ml/.venv/Scripts/python ml/build_explainer.py    # refresh docs/ml-explainer.html
```
ML conventions: evaluate **leave-one-patient-out** only (never a random split, because windows overlap);
report sensitivity, specificity and latency from freeze onset; the model target is int8, under 50 KB.
Visual explainer of the ML work: `docs/ml-explainer.html` (offline, open in any browser).

## Other tracks
<!-- Piyush / Abhishek: add your folder's files, commands and conventions here. -->

## Working style
- Keep changes small and in your own track; run the script you touched before calling it done.
- When you finish a checklist task, tell the user and offer to tick it and write its note in the live checklist
  (what was built, where, the numbers). Only write there when the user says so.
- Commit messages start with the task id, e.g. `5.3: train 1D-CNN, LOPO results`.
