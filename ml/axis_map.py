"""Map our LIS2DH axes onto Daphnet's forward / vertical / lateral (task 5.1).

Daphnet convention (ankle sensor): channel 0 forward (walking direction),
channel 1 vertical (+1000 mg when standing), channel 2 lateral.

Our mapping depends on how the board sits in the shin mount (task 3.7), so it is a
setting, not a guess. Fill MAPPING in once the mount is fixed:
  1. Stand still for 10 s wearing the mount and log it (shin firmware logging mode, 4.1).
  2. `python axis_map.py that_log.csv` prints which of our axes carries gravity and its sign.
     That axis becomes "vert", signed so it reads about +1000 mg.
  3. Take one step forward: the axis with the big first swing is "fwd".
     Sign it so a forward step reads positive like Daphnet; the remaining axis is "lat".

MAPPING: for each Daphnet channel (fwd, vert, lat), the (our axis, sign) it comes from.
"""
import sys

import numpy as np

# Measured with the 3D-printed pod worn on the outer shin (TOP to the knee, FRONT forward). Only valid for that wearing position.
# Sun 6 Dec 06:33 (Piyush, firmware/shin/tests/test_5_5_axis_map): standing x = +1008 mg, leaning forward z changed by -670 mg.
MAPPING = {"fwd": ("z", +1), "vert": ("x", +1), "lat": ("y", +1)}
_IDX = {"x": 0, "y": 1, "z": 2}


def to_daphnet(acc_xyz, mapping=MAPPING):
    """acc_xyz: [..., 3] our LIS2DH x, y, z in mg -> [..., 3] Daphnet fwd, vert, lat in mg."""
    acc_xyz = np.asarray(acc_xyz, dtype=np.float32)
    return np.stack([s * acc_xyz[..., _IDX[a]] for a, s in (mapping[k] for k in ("fwd", "vert", "lat"))], -1)


def gravity_axis(acc_xyz):
    """From a standing-still recording: (axis name, sign, mean mg per axis)."""
    mean = np.asarray(acc_xyz, dtype=np.float64).mean(0)
    i = int(np.argmax(np.abs(mean)))
    return "xyz"[i], int(np.sign(mean[i])), mean


if __name__ == "__main__":
    # CSV with columns x,y,z (mg), header optional: last three numeric columns are used.
    d = np.genfromtxt(sys.argv[1], delimiter=",", skip_header=1)[:, -3:]
    ax, sign, mean = gravity_axis(d)
    print(f"mean x={mean[0]:.0f} y={mean[1]:.0f} z={mean[2]:.0f} mg")
    print(f'gravity on {ax}: set MAPPING["vert"] = ("{ax}", {sign:+d})')
