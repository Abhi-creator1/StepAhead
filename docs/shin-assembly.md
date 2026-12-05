# Shin node assembly (3D-printed pod v3)

Status Sat 5 Dec, 22:15: assembled, cables shortened by soldering (task 2.8), **lid closes**. Sensor and motor tested again after soldering, and the node talks to the Pi over the StepAhead hotspot (task 2.5).

Print files: `assets/shin-pod-v3-base.stl` (saddle that sits on the calf, strap slots on both sides) and `assets/shin-pod-v3-lid.stl`.
Full pin tables: `firmware/WIRING.md`.

## Pockets in the base

![Pockets in the printed base](images/shin-pod-pockets.jpg)

| Pocket (marked on the print) | Part | Placement |
|---|---|---|
| **Vib motor** (one end, with a hole) | No. 9 Vibration motor module (DFR0440) | Board in the pocket; vibration goes through the pod floor to the leg |
| **ESP32** (other end, long and narrow) | Arduino Nano ESP32 | USB-C points out over the end wall, toward the power bank |
| **Acc.** (same end as the ESP32) | No. 29 LIS2DH accelerometer (SEN0224) | Flat, chip side up, as far from the motor as possible (see test 1.6) |
| Two ridges below the motor pocket | Cable guide | Motor cable runs between them to the Nano |

## Wiring inside the pod (no breadboard)

Same wiring as the bench tests; the Gravity cables plug straight onto the Nano's pins.

| Part | Wire | Nano ESP32 |
|---|---|---|
| No. 29 LIS2DH accelerometer (SEN0224) | + (red) | **3.3V** (never 5 V) |
| | − (black) | GND (pin row 1) |
| | D (SDA) | A4 |
| | C (SCL) | A5 |
| No. 9 Vibration motor module (DFR0440) | D (signal) | D5 (PWM) |
| | + (red) | VBUS (5 V from USB / power bank) |
| | − (black) | GND (pin row 2) |
| Power bank | USB-C cable | Nano USB-C |

![Wired pod, power bank underneath](images/shin-pod-wired.jpg)

## Test after assembly

Sketch `firmware/shin/tests/test_1_6_plotter`, Serial Plotter at 115200: the acceleration line moves when the pod is tilted and the motor buzzes. **Passed** (Piyush, Sat 15:48).

## Cable shortening (2.8): done

Each Gravity cable was cut in the middle, the extra length removed, and the wires soldered back colour to colour with heat-shrink, joints staggered. Both plugs stayed as they were, so the pin table above is unchanged. Re-tested after soldering with `firmware/shin/tests/test_1_6_plotter`: accelerometer line follows tilting and shaking, motor buzzes (Piyush, Sat 17:52).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Upload fails: `LIBUSB_ERROR_TIMEOUT`, `LIBUSB_ERROR_IO` or `No DFU capable USB device` | Nano not in bootloader mode, or port changed | Double-tap reset (LED pulses green), select the port again, upload. Last resort: B1 to GND while plugging in USB, then Sketch > Upload Using Programmer |
| After soldering: motor line shows buzzing in the plotter but nothing vibrates, or the USB port disconnects every time the motor buzzes | Motor current or motor noise on the USB connection | Check motor + on **VBUS** (not 3.3V) and no short between motor + and -. Keep the motor cable away from the USB cable. Test on the power bank: that is how it runs at the demo. Resolved Sat 17:52, runs without dropouts since |
| Short cue pulses feel the same at PWM 160 and 255 | 150 ms is too short for the motor to reach full speed | Use PWM 255 for short cue pulses (note 1.5); compare strengths with `test_1_5_motor` (1.5 s buzzes) |
| `shin_main` prints `NOT connected` although laptops join StepAhead | Pi hotspot on **channel 13** with **WPA1**: the ESP32 only connects on channels 1-11 and only to WPA2 or newer | On the Pi: `sudo nmcli connection modify StepAhead 802-11-wireless.band bg 802-11-wireless.channel 6 802-11-wireless-security.proto rsn 802-11-wireless-security.pairwise ccmp 802-11-wireless-security.group ccmp`, then `sudo nmcli connection down StepAhead && sudo nmcli connection up StepAhead`. Diagnose with `firmware/shin/tests/test_wifi_check` (lists channel and security of every network) |
| Dashboard graph stays flat although the pod is connected | Normal: the graph shows p, and p is 0 unless the leg trembles | Check the pill "Leg: connected"; shake the pod fast (about 5 per second) to see p rise |

## Still to do

1. **ON/OFF switch (2.9):** USB cable with an inline switch between power bank and Nano (required by the rules).
2. **Fix the parts** with hot glue instead of tape; keep wires off the motor.
3. **Strap:** no Velcro available; tape or an elastic band through the strap slots. Mark TOP and FRONT on the lid: the axis mapping (5.5 step B) is only valid for one wearing position.
4. **Axis mapping (5.5 step B):** `firmware/shin/tests/test_5_5_axis_map` with the pod on the shin (10 s standing + walking).
5. **Photos** of the closed pod and of the pod on the shin.
