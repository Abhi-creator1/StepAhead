# StepAhead wiring (tested in Phase 1)

Every connection below was bench-tested (tasks 1.3 to 1.10, 1.15). Kit numbers refer to the DFRobot Gravity kit list.
The shin node is now assembled in the 3D-printed pod with this same wiring: see `docs/shin-assembly.md`.

## Shin node: Arduino Nano ESP32 (3.3 V logic, never put 5 V on a GPIO pin)

| Part | Pin on part | Nano ESP32 | Notes |
|---|---|---|---|
| No. 29 LIS2DH accelerometer (SEN0224) | SDA | A4 | I2C address 0x18, ±8 g, 100 Hz, values in mg |
| | SCL | A5 | |
| | VCC | 3.3V | |
| | GND | GND | |
| No. 9 Vibration motor module (DFR0440) | Signal | D5 (PWM) | Short cue pulses (150 ms) PWM 255; long buzzes PWM 160 |
| | VCC | VBUS (5 V from USB) | |
| | GND | GND | |
| Power | USB-C | Power bank | ~26 min tested without reset (1.15) |

## Base station: Arduino UNO R4 (5 V logic)

| Part | Pin on part | UNO R4 | Notes |
|---|---|---|---|
| No. 32 16x2 RGB LCD (DFR0464 V2.0) | SDA | SDA | I2C: text 0x3E, backlight 0x2D |
| | SCL | SCL | |
| | VCC | 5V | |
| | GND | GND | |
| No. 11 Digital speaker module (FIT0449) | Signal | D9 | Metronome with tone() |
| | VCC | 5V | |
| | GND | GND | |
| No. 5 Push button (DFR0029) | Signal | D2 | Idle LOW, pressed HIGH, 30 ms debounce |
| | VCC / GND | Uno | |
| Laptop or Pi 5 | USB | USB | Serial 115200 baud, line ending "New Line" |

## Sketches

| Folder | Board | Task |
|---|---|---|
| `base/base_1_10_uno` | UNO R4 | 1.10 base station (ALERT / CLEAR / COUNT, button -> LABEL,false_alarm) |
| `base/tests/test_1_7_speaker` | UNO R4 | 1.7 speaker test |
| `base/tests/test_1_8_lcd` | UNO R4 | 1.8 LCD test |
| `base/tests/test_1_9_button` | UNO R4 | 1.9 button test |
| `shin/tests/test_1_4_accel` | Nano ESP32 | 1.4 accelerometer test |
| `shin/tests/test_1_5_motor` | Nano ESP32 | 1.5 motor test |
| `shin/tests/test_1_6_plotter` | Nano ESP32 | 1.6 motor vs accelerometer (Serial Plotter) |
| `shin/tests/test_1_15_powerbank` | Nano ESP32 | 1.15 power bank test v3 (use this one) |
| `shin/tests/test_1_15_powerbank_early` | Nano ESP32 | earlier 1.15 version |

## Not in use: 1.8" TFT display (task 1.16, parked)

Joy-IT RB-TFT1.8 (ST7735R, 128x160, **3.3 V logic**). Tried on the UNO R4 on Sun 6 Dec with 1 kOhm series resistors in SCL, SDA, DC, CS (VCC and RES on 3.3V): backlight on, but the screen stayed white, also with software SPI and with all 24 pin orders (`base/tests/test_tft_find_pins`). Not yet tried: VCC on 5V (the board has its own regulator), 1k/2k dividers instead of series resistors, or the display on a 3.3 V board. Never connect its signal pins directly to the 5 V UNO. Firmware for it: `base/base_tft` (same serial commands as `base_1_10_uno`). The base station uses the 16x2 RGB LCD.
