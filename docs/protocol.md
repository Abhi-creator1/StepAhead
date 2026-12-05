# StepAhead message protocol (task 2.7)

Plain JSON over UDP. No acknowledgements, no re-sending. Pi hotspot address: 10.42.0.1.

## ESP32 shin node -> Pi, UDP port 5005
| `t` | When | Fields |
|---|---|---|
| `STATUS` | 4 times per second | `seq` (int, +1 each packet), `p` (freeze probability 0-1), `fi` (freeze index), `batt` (%) |
| `FREEZE_START` | cue starts | `seq`, `p` |
| `FREEZE_END` | cue stops | `seq`, `p` |

Events are sent 3 times in a row with the same `seq`; the Pi ignores repeats.
Example: `{"t":"STATUS","seq":12,"p":0.04,"fi":-2.7,"batt":87}`

## Pi -> ESP32, UDP port 5006 (to the ESP32's IP)
`{"t":"CANCEL"}` stop the cue (camera says calm stop) - `{"t":"CUE_ON"}` start the cue - `{"t":"THRESHOLD","v":0.72}` set the personalised threshold

## Pi -> Uno R4, USB serial 115200, one line each
`ALERT,102` (red + metronome at 102 bpm) - `CLEAR` - `COUNT,3`
Uno -> Pi: `LABEL,false_alarm` when the button is pressed.
