# ML model on the Nano ESP32 (task 5.5): progress

Status Sat 5 Dec, 22:20. Owner: Piyush. Paused here; the demo fallback is `firmware/shin/shin_main` (freeze index, Abhishek), which already works with the Pi.

Goal: Shubham's int8 CNN (`ml/models/fog_model_data.h`) runs on the shin node and drives the vibration cue, with the internet off.

## Done

### Step A: model runs on the Nano and matches the laptop (also covers 5.7)

- Library: **Chirale_TensorFLowLite** (Arduino Library Manager).
- Sketch: `firmware/shin/tests/test_5_5_model_check` (contains a copy of `fog_model_data.h`; re-copy it if the model is retrained).
- Model 22 KB, tensor arena 7.7 KB of 60 KB, all 8 ops found (CONV_2D, MAX_POOL_2D, MEAN, RESHAPE, EXPAND_DIMS, CONCATENATION, FULLY_CONNECTED, LOGISTIC).
- Inference **18 ms** per window (a window comes every 250 ms).
- Same windows on the Nano and on the laptop (TFLite):

| Window | Laptop p | Nano p |
|---|---|---|
| Exact still (Shubham's check) | 0.000 | 0.000, x[0] = -1 |
| Standing with noise | 0.020 | 0.043 |
| Walking 1-2 Hz | 0.000 | 0.000 |
| Trembling 5 Hz | 0.988 | 0.977 |

- The six features computed on the Nano equal `ml/features.py` (loco 0.5-3.0 Hz = bins 1-6, freeze >3-8 Hz = bins 7-16, power = abs(rfft)^2 / 128).
- Pitfall: read input tensors **before** `Invoke()`. TFLite Micro reuses that memory during inference.

## To do

### Step B: axis mapping (about 5 min)

- Sketch: `firmware/shin/tests/test_5_5_axis_map`.
- Strap the pod on the shin exactly as at the demo; mark TOP and FRONT on the lid. Phase 1 stand still 10 s, phase 2 walk slowly 10 s.
- Result: which sensor axis is vertical (about +-1000 mg standing, sign so it reads +1000), forward (biggest swing while walking) and lateral.
- Put it into `ml/axis_map.py` (`MAPPING`) and into the firmware.

### Step C: ML firmware drives the cue (about 30-60 min)

- Start from `shin_main` and keep everything except `computeP()`: Wi-Fi, UDP protocol (`docs/protocol.md`), CANCEL / CUE_ON / THRESHOLD from the Pi, cue pattern, gating while the motor is on.
- Sampling: the model needs **64 Hz**. The LIS2DH has no 64 Hz rate: run it at 200 Hz and take the latest sample on a 64 Hz timer.
- Every 16 new samples (0.25 s): last 128 samples per axis -> mapping to fwd / vert / lat -> features + raw window exactly as in `test_5_5_model_check` -> p.
- Trigger from Shubham's hand-off: cue on when p > 0.8 (2 windows), off when p < 0.3 for 1 s. Send p in STATUS as now.
- Test: wear the pod; walking gives no cue, trembling in place starts the cue within about 1 s, dashboard shows the freeze.
- Then tick 5.5 on the Implementation page.

### Open question for the team

`shin_main` computes its freeze index on |acc| with bands 0.5-2.5 / 3-7.5 Hz and its own power units, while `ml/features.py` uses per-axis bands 0.5-3 / >3-8 Hz. Step C uses the `ml/features.py` definition, so Shubham's thresholds and the model inputs match.
