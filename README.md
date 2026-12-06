# StepAhead

### *The feet may freeze. The journey doesn't have to.*

**Detecting freezing of gait in Parkinson's disease on the edge, and cueing the next step in under a second, with no internet.**

KA:IGNITE 2026 hackathon · Track: **Edge AI** · Team **Wave**

> ### ▶ Demo video (2 min): **[youtu.be/ILdJ33SCwtQ](https://youtu.be/ILdJ33SCwtQ)**

<p align="center">
  <a href="https://youtu.be/ILdJ33SCwtQ"><img src="docs/media/stepahead-thumbnail.jpg" alt="Watch the StepAhead demo video on YouTube" width="70%"></a>
</p>

<p align="center">
  <img src="docs/media/stepahead-dashboard.gif" alt="Offline dashboard: leg probability rises, FREEZE: cueing, camera confirms hips stopped, episode logged" width="62%">
  <img src="docs/media/stepahead-walk.gif" alt="Walking test in front of the Pi camera with the shin pod" width="34%">
</p>
<p align="center"><em>Left: the Pi's offline dashboard during a live test (2x speed). A mimicked freeze makes the leg probability jump, cuePOD starts the vibration cue, the Hailo pose model sees the hips stop, and the episode is logged as leg + camera. Right: the walking test with the shin pod (3x speed).</em></p>

> Proof of concept built in one weekend. All freezes in the demo are mimicked by team members (see [What is real and what is simulated](#what-is-real-and-what-is-simulated)).

<p align="center">
  <img src="demos/StepAhead_shin_%20%281%29.jpeg" alt="Shin pod strapped to the calf" height="300">
  <img src="demos/StepAhead_shin_%20%285%29.jpeg" alt="Shin pod, side view with power cable" height="300">
  <img src="demos/Cam_Pi_base.jpeg" alt="Raspberry Pi 5 with AI HAT on the 3D-printed camera stand" height="300">
  <img src="demos/lcd.jpeg" alt="Uno R4 base station: LCD shows StepAhead OK, 0 freezes today" height="300">
</p>
<p align="center"><em>cuePOD on the shin · HomePOD (Pi 5 + Hailo-8) on the printed camera stand · BasePOD (Uno R4)</em></p>

---

## The problem

Freezing of gait (FoG) is one of the most disabling symptoms of Parkinson's disease: mid-walk, the feet suddenly feel "glued to the floor" while the body keeps moving forward. It causes many of the falls in Parkinson's. Freezes last seconds, so help has to arrive in **about a second**, and it has to work anywhere: at home, in a supermarket, on a walk, with or without Wi-Fi.

A well-known way to break a freeze is a **rhythmic external cue**. The brain's automatic stepping rhythm is impaired, but movement driven by an outside signal still works, so the person "borrows" the beat and steps to it. A cue that runs all the time loses its effect, so the ideal device stays quiet and cues **only when a freeze starts**.

## What we built

In one weekend we designed, printed, wired, trained and connected a three-part edge system. The part that matters for safety runs entirely on a microcontroller worn on the shin.

- We **3D-printed cuePOD**, a calf pod that holds the Nano ESP32, accelerometer and vibration motor, and a **camera stand** for the Pi.
- We **wrote the shin firmware** that detects freezes on the device and cues within a second.
- We **trained a CNN on real patient data, quantised it to int8 and deployed it on the Nano** as an edge AI model.
- We **built HomePOD on the Raspberry Pi 5**: Wi-Fi hotspot, pose model on the Hailo-8, leg + camera fusion, threshold personalisation and an offline dashboard.
- We **built BasePOD on an Arduino Uno R4**, with an LCD, metronome and a false-alarm button.

| Part | Hardware | Role |
|---|---|---|
| **cuePOD** (on the shin) | Arduino Nano ESP32 + LIS2DH accelerometer + vibration motor, in a 3D-printed calf pod | Samples the leg at 64 Hz and every 0.25 s runs **AI #1, an int8 1D-CNN (TensorFlow Lite Micro)** on the last 2 s. When it detects a freeze it **starts the main cue: a rhythmic vibration against the shin (102 beats/min)** that the person feels and steps to. Works on its own and never waits for anything else. |
| **HomePOD** (at home) | Raspberry Pi 5 + AI HAT (Hailo-8, 26 TOPS) + Camera Module 3 | Runs its own Wi-Fi hotspot, receives the shin's data, runs **AI #2, a pose model on the Hailo-8**, to check whether the person is really stuck, cancels false alarms, logs episodes, **personalises the shin's threshold**, serves an offline dashboard. |
| **BasePOD** (base station) | Arduino Uno R4 + 16x2 RGB LCD + speaker + button | For carers and the room: shows the alert on a red LCD, plays the same beat on a speaker, and has a **"false alarm" button** that labels the episode. The vibration on the shin stays the main cue. |

```mermaid
flowchart LR
    subgraph SHIN["cuePOD: Nano ESP32 on the shin (AI 1)"]
        direction TB
        A["Accelerometer<br/>3 axes, 64 Hz"] --> B["int8 1D-CNN<br/>22 KB, 18 ms per window"]
        B --> C{"Freeze?"}
        C -- yes --> D["Vibration cue on the shin<br/>102 beats/min (main cue)"]
    end

    subgraph PI["HomePOD: Pi 5 + Hailo-8 (AI 2)"]
        direction TB
        E["Camera Module 3"] --> F["YOLOv8 pose<br/>on the Hailo-8 NPU"]
        F --> G{"Hips stuck?"}
        G -- yes --> H["Confirmed freeze<br/>episode log + dashboard"]
        G -- "no, still walking" --> X["Cancel false alarm"]
        H --> P["Personalised<br/>threshold"]
    end

    subgraph BASE["BasePOD: Uno R4"]
        direction TB
        J["Red LCD alert<br/>+ metronome for carers"]
        K["False-alarm<br/>button"]
    end

    C -- "FREEZE_START<br/>(UDP over Pi hotspot)" --> G
    X -- CANCEL --> D
    P -- THRESHOLD --> B
    H -- ALERT --> J
    K -- "label" --> P
```

<p align="center"><em>Everything runs on HomePOD's own Wi-Fi hotspot: no internet, no cloud. Outdoors, cuePOD works alone.</em></p>

### Private by design: everything stays in the home

HomePOD (the Raspberry Pi 5) **is** the whole infrastructure. It creates its own Wi-Fi network, cuePOD and BasePOD connect only to it, and the dashboard is served from it. There is **no cloud, no external server and no other computer** in the loop.

- **Camera video never leaves the Pi.** Frames are processed in memory on the Hailo-8 and never saved or sent anywhere.
- **Health data stays local.** Freeze episodes and labels are stored on the Pi, in the home, owned by the patient.
- **Works with no internet at all.** Nothing depends on a connection, so there is nothing to go down and nothing to leak.

### How the pieces work together

1. **Detect on the leg (cuePOD, AI #1).** Every 0.25 s cuePOD feeds the last 2 s of 3-axis acceleration into a 22 KB int8 CNN running on the ESP32 (18 ms per inference). Alongside the raw signal, the model gets the *freeze index* per axis: the energy in the "trembling" band (3 to 8 Hz) typical of a freeze, compared with the walking band (0.5 to 3 Hz). When the freeze probability is over the threshold (0.8 by default) in two windows in a row, the cue starts; it stops once the probability stays below 0.3 for 1 s, or when the Pi sends `CANCEL`.
2. **Cue immediately, on the body.** cuePOD's vibration motor pulses at 102 per minute against the shin: a private, physical cue the person feels and steps to. BasePOD shows a red alert and plays the same beat for carers. Outdoors, cuePOD works completely alone.
3. **Confirm with the camera (HomePOD, AI #2).** One second after a leg alarm, the Pi checks the Hailo pose model: if the hips are still moving forward, the person is walking and the alarm is cancelled ("camera: still walking"); if the hips are stuck, the episode is confirmed as *leg + camera*.
4. **Learn the person.** Confirmed freezes, missed freezes, false-alarm button presses and stretches of normal walking become labels. The Pi picks the threshold that best separates this person's freezes from their normal walking and sends it to cuePOD (`THRESHOLD`). The leg model gets better for the person who wears it, and keeps that threshold when it leaves the house.

### Why edge AI

- **Embodied AI:** StepAhead senses the body (leg motion and posture) and acts on it physically, with a vibration cue the person can feel, in a closed loop of under a second.
- **Two AI models, both on the edge:** a CNN on a microcontroller on the leg, and a pose model on the Hailo-8 NPU at home. No inference leaves the devices.
- **Latency:** the cue must start in about 1 s; a round trip to a server is not acceptable.
- **Works anywhere:** no network on a walk outside; cuePOD needs nothing else.
- **Privacy:** everything is hosted on HomePOD's own hotspot. Camera frames stay in memory and are never saved or sent; episode data never leaves the home.
- **Low power, low cost:** a microcontroller on the leg, a power bank in the pocket.

## Bill of materials

**cuePOD (on the shin)**

| Qty | Part | Notes |
|---|---|---|
| 1 | Arduino Nano ESP32 | Runs detection, cue and Wi-Fi |
| 1 | DFRobot Gravity LIS2DH triple-axis accelerometer (SEN0224) | I2C, ±8 g, 100 Hz |
| 1 | DFRobot Gravity vibration motor module (DFR0440) | Cue motor, PWM on D5 |
| 1 | USB power bank | Carried in a pocket or on the belt, not on the leg |
| 1 | USB-C cable with inline on/off switch | Power bank to Nano |
| 1 | 3D-printed shin pod: base + lid (PLA) | `assets/shin-pod-v3-*.stl`, base about 3 h at 0.2 mm |
| 4 | M3 socket-head screws | Close the lid (thread into 2.6 mm pilot holes) |
| 1 | Strap with clips | Through the slots in the pod, around the calf |

**HomePOD (at home)**

| Qty | Part | Notes |
|---|---|---|
| 1 | Raspberry Pi 5 | Raspberry Pi OS Trixie, runs the hotspot, server and dashboard |
| 1 | Raspberry Pi AI HAT+ with Hailo-8 (26 TOPS) | Runs the YOLOv8m-pose model |
| 1 | Raspberry Pi Camera Module 3 + ribbon cable | Pose input, frames are never stored |
| 1 | microSD card + USB-C power supply for the Pi | |
| 1 | 3D-printed camera stand: base + tilt arm (PLA) | `assets/camera-stand-*.stl`, base about 2.5 h at 0.2 mm |
| 1 | M3 screw + nut | Tilt hinge of the camera stand |
| 4 + 4 | M2.5 standoffs/screws, M2 screws | Pi 5 on the stand shelf, camera board on the tilt arm |

**BasePOD (base station)**

| Qty | Part | Notes |
|---|---|---|
| 1 | Arduino UNO R4 | USB serial to the Pi |
| 1 | DFRobot Gravity 16x2 RGB LCD (DFR0464) | Status and freeze count |
| 1 | DFRobot Gravity digital speaker module (FIT0449) | Metronome at 102 beats/min |
| 1 | DFRobot Gravity push button (DFR0029) | "False alarm" label |
| 1 | USB cable | UNO R4 to the Pi |

Pin tables for every part: [`firmware/WIRING.md`](firmware/WIRING.md). Printed on a Prusa CORE One L; slicer files (`.3mf`, `.bgcode`) are in `assets/`.

## The edge AI models

**Data.** [Daphnet Freezing of Gait](https://archive.ics.uci.edu/dataset/245/daphnet+freezing+of+gait) (10 Parkinson's patients, shank accelerometer). We resampled to 64 Hz and cut 2 s windows with a 0.25 s hop: **71,055 windows, 6,870 freeze (9.7%)**.

**Evaluation.** Always **leave-one-patient-out**: the model is scored on a patient it never saw (a random split would leak, because windows overlap).

**Baseline: freeze index** (Moore et al., 2008), thresholds learned on 9 patients and tested on the 10th: mean **sensitivity 0.85, specificity 0.73** ([`ml/results/baseline_fi.csv`](ml/results/baseline_fi.csv)).

**AI #1, on cuePOD: 1D-CNN**, 3 conv layers (16/32/32 filters) + global average pooling + dense, with the freeze index as an extra input. 9,617 parameters, **int8-quantised to 22 KB**. **Runs live on the Nano ESP32** in the demo firmware (`firmware/shin/shin_ml`) with TensorFlow Lite Micro: **18 ms per inference** (a window arrives every 250 ms), 7.7 KB tensor arena, outputs matching the laptop (e.g. 5 Hz tremble window: laptop p = 0.988, Nano p = 0.977). Details: [`docs/ml-on-nano.md`](docs/ml-on-nano.md), [`ml/models/fog_cnn_config.json`](ml/models/fog_cnn_config.json).

<p align="center">
  <img src="docs/media/cuepod-cnn-explained.png" alt="cuePOD's 1D-CNN layer by layer: 2 s of 3-axis shin motion, three conv layers, global average pooling joined with 6 freeze-index numbers, a 32-neuron dense layer and a sigmoid output p that starts the vibration cue above 0.8 and stops it under 0.3" width="100%">
</p>
<p align="center"><em>Inside cuePOD's network. Purple: features the CNN learns itself. Teal: the classic freeze index, given as a hint. Orange: the freeze and the cue.</em></p>

**AI #2, on HomePOD: pose estimation on the Hailo-8.** YOLOv8m-pose through the Hailo pipeline. Calibrated on our walkway (3 m tape test, confirmed by timed walks). Finding: at 3 to 4 m the pose model **cannot** see small leg trembles, so trembling is the shin's job and the camera judges only *hip progress* (walking vs. stuck). Walking toward/away from the camera is detected from the body's size change, and a 1 s hold stops turns from counting as freezes.

![1D-CNN training curves](ml/results/cnn_final_curves.png)

## Results from our tests

All measured on our hardware during the weekend, with team members mimicking freezes.

| Test | Result |
|---|---|
| CNN on the Nano ESP32 vs. the laptop | Same outputs on test windows (5 Hz tremble: laptop p = 0.988, Nano p = 0.977; standing: 0.020 vs 0.043; walking: 0.000 vs 0.000). Features computed on the Nano are identical to `ml/features.py`. |
| Inference on the Nano ESP32 | **18 ms** per window, model 22 KB, tensor arena 7.7 KB; a new window every 250 ms |
| Pod worn on the shin, `shin_ml` live (2 min run) | Standing and normal walking: freeze probability about 0, **no cue**. Trembling in place: probability above 0.8, **8 cue episodes with motor buzz** across the trembling bouts. Single spikes did not trigger a cue (2-window rule). |
| Leg → Pi → Uno alert, internet off | Full chain works on the Pi's own hotspot with all other networks off |
| Shin node on a power bank (Wi-Fi on, motor pulsing) | About 26 min without a reset or power bank shut-off |

## What is real and what is simulated

As required by the hackathon rules:

| | Status |
|---|---|
| cuePOD: accelerometer, int8 CNN freeze detection on the ESP32, vibration cue, Wi-Fi link to the Pi | **Real**, running live on the Nano ESP32 in the 3D-printed pod throughout the demo (`firmware/shin/shin_ml`) |
| Freezes in the demo | **Mimicked** by healthy team members (trembling in place). We had no patients and no clinical testing. |
| CNN training data | **Public dataset** (Daphnet, 10 patients), not our own recordings. |
| Camera pose on the Hailo-8, fusion and cancel/confirm logic, episode log, dashboard (HomePOD), BasePOD | **Real**, running live and offline |
| Threshold personalisation | **Real code**, mainly tested with `pi/fake_shin.py`, a simulated shin node that sends strong and weak freezes. A few labels from live tests. |
| Not built | Clinical validation, outdoor phone app, long battery life. The 1.8" TFT display was tried and parked. |

## Repository

```
firmware/
  shin/shin_ml/          Nano ESP32 shin node with the int8 CNN (demo firmware)
  shin/shin_main/        freeze-index fallback without the CNN
  shin/tests/            bench tests, incl. test_5_5_model_check (int8 CNN on the Nano)
  base/base_1_10_uno/    Uno R4 base station (LCD, metronome, false-alarm button)
  WIRING.md              pin tables for every part
pi/
  stepahead_server.py    UDP receiver, fusion, episode log, threshold personalisation, dashboard (:8000)
  camera_pose.py         Hailo-8 pose model → walking / stopped / freeze
  fake_shin.py           simulated shin node for testing
  system/                systemd units (server and camera start at boot)
ml/                      CNN pipeline: Daphnet preparation, freeze-index baseline, 1D-CNN training, int8 quantisation
assets/                  3D-printable shin pod and camera stand (STL, STEP, 3MF)
docs/                    protocol, shin assembly, CNN-on-Nano notes, model explainer
```

<p align="center">
  <img src="assets/shin-pod-v3-render.png" alt="Shin pod CAD render" height="260">
  <img src="docs/images/shin-pod-wired.jpg" alt="Shin pod wired inside" height="260">
</p>

More demo clips and photos: [`demos/`](demos/).

## Run it

**cuePOD** (Arduino IDE, board "Arduino Nano ESP32"): install the **Chirale_TensorFlowLite** library, copy `firmware/shin/shin_ml/secrets.example.h` to `secrets.h`, fill in the hotspot name, password and Pi IP (`10.42.0.1`), upload `shin_ml`. (`shin_main` is the fallback without the model; `shin_ml` also falls back to the freeze index by itself if the model fails to load.) `secrets.h` is git-ignored, so the hotspot password never lands in the repo.

**Wear the pod the same way every time.** The sensor axes were mapped on the shin (forward = +Z, vertical = +X, lateral = +Y, see [`ml/axis_map.py`](ml/axis_map.py)); turning the pod changes what the model sees. Wiring: [`firmware/WIRING.md`](firmware/WIRING.md), assembly: [`docs/shin-assembly.md`](docs/shin-assembly.md).

**BasePOD:** upload `firmware/base/base_1_10_uno` to the Uno R4 and plug it into the Pi by USB.

**Raspberry Pi 5** (Raspberry Pi OS Trixie, AI HAT with Hailo-8, [hailo-apps](https://github.com/hailo-ai/hailo-apps) installed):
```bash
sudo apt install python3-flask python3-serial
python3 pi/stepahead_server.py                 # dashboard on http://10.42.0.1:8000
cd ~/hailo-apps && source setup_env.sh
python ~/StepAhead/pi/camera_pose.py --input rpi
# no shin node at hand? python3 pi/fake_shin.py
```
Both services can start at boot with the units in `pi/system/`. Message formats: [`docs/protocol.md`](docs/protocol.md).

**CNN training** (Python 3.12/3.13): see [`ml/README.md`](ml/README.md). `prepare_daphnet.py` → `baseline_fi.py` → `train_cnn.py` → `quantize.py`.

## Built on

We built StepAhead on top of these, and credit them as the hackathon rules ask:

- **Daphnet Freezing of Gait dataset** (UCI). Bächlin et al., "Wearable Assistant for Parkinson's Disease Patients With the Freezing of Gait Symptom", IEEE Trans. Inf. Technol. Biomed. 14(2), 2010.
- **Freeze index**: Moore, MacDougall and Ondo, "Ambulatory monitoring of freezing of gait in Parkinson's disease", J. Neurosci. Methods 167(2), 2008.
- **YOLOv8m-pose** (Ultralytics) on the Hailo-8 via Hailo's Model Zoo and [hailo-apps](https://github.com/hailo-ai/hailo-apps); our camera script builds on its pose-estimation example.
- TensorFlow / TensorFlow Lite Micro, Arduino cores, DFRobot LCD library, NumPy, SciPy, pandas, scikit-learn, Flask, OpenCV.
- Parts of the code and documentation were written with AI assistance (Claude).

---

<p align="center"><b><i>Because sometimes, all they need is a step ahead.</i></b></p>
