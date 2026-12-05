# ml/: freeze-of-gait model

Setup: see the top of `requirements.txt` (Python 3.12 or 3.13 venv in `ml/.venv`).

## Data (tasks 5.1, 5.2)
1. Download Daphnet: https://archive.ics.uci.edu/static/public/245/daphnet+freezing+of+gait.zip
   and unzip it into `ml/data/raw/daphnet/` (git-ignored).
2. `ml/.venv/Scripts/python ml/prepare_daphnet.py` builds `ml/data/processed/daphnet_windows.npz`:
   2 s windows (128 x 3, ankle fwd/vert/lat in mg, 64 Hz), 0.25 s hop, label 0 dropped,
   freeze if more than half the window is labelled freeze, plus subject ids for
   leave-one-patient-out splits and the freeze index per axis as an extra input.
   71,055 windows, 6,870 freeze (9.7%). Subjects 4 and 10 have no freezes.
3. `ml/.venv/Scripts/python ml/baseline_fi.py` scores the freeze index leave-one-patient-out,
   giving the numbers the CNN must beat. Output: `ml/results/baseline_fi.csv`.

## Freeze-index baseline (vertical axis, thresholds fit on the other 9 subjects)
Mean over subjects: sensitivity 0.85, specificity 0.73. Thresholds come out at about
`fi > -0.5` and `log10 power > 4.0`. The detector is often already firing when a freeze starts,
so the median delay reads 0 s. That is partly false alarms, not speed.

## Matching the firmware (4.3)
`features.py` is the reference: window 128 samples at 64 Hz, mean removed,
power = |rfft|² / 128, loco = bins 0.5-3 Hz, freeze = bins above 3 up to 8 Hz,
`fi = ln(freeze / loco)`, `power = log10(loco + freeze)`. The thresholds above only carry over
if the ESP32 uses the same scaling, on mg values.

## Axis mapping
`axis_map.py` converts our LIS2DH x/y/z to Daphnet's fwd/vert/lat. The mapping in it is a
placeholder until the shin mount (3.7) is fixed; its docstring says how to set it from a
10 s standing recording.
