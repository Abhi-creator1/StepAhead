# Shin node assembly (3D-printed pod v3)

Status Sat 5 Dec, 16:00: assembled and tested inside the pod (sensor reads, motor buzzes). Cables still need shortening (task 2.8) so the lid closes.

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

## Still to do

1. **Shorten the cables (2.8):** the Gravity cables are about 20 cm too long, so the lid does not close. Cut each cable in the middle, remove the extra length (route + 2 cm slack), solder colour to colour with heat-shrink, staggering the joints. Both plugs stay as they are. One cable at a time.
2. **Fix the parts:** tape for now; hot glue once the cables are short. Keep wires off the motor so it does not rattle.
3. **ON/OFF switch (2.9):** USB cable with an inline switch between power bank and Nano.
4. **Strap:** no Velcro available; tape or an elastic band through the strap slots.
5. **10 s standing log** for Shubham's axis mapping (`ml/axis_map.py`), once the pod is on the shin.
