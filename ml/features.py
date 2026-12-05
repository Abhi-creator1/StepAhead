"""Freeze index (Moore et al. 2008), defined exactly as the ESP32 computes it (task 4.3).

One window = 128 samples at 64 Hz (2 s), so FFT bins are 0.5 Hz apart.
    loco band   0.5-3 Hz
    freeze band 3-8 Hz
    fi    = ln(power_freeze / power_loco)   (log, so the protocol's "fi":-2.7 style values)
    power = power_freeze + power_loco       (low = standing still; Baechlin gates on this)

Keep this file and the firmware in step: if one changes, change the other.
"""
import numpy as np

from daphnet import FS

WIN = 128
LOCO = (0.5, 3.0)
FREEZE = (3.0, 8.0)
EPS = 1e-6

_f = np.fft.rfftfreq(WIN, 1 / FS)
_loco = (_f >= LOCO[0]) & (_f <= LOCO[1])
_frz = (_f > FREEZE[0]) & (_f <= FREEZE[1])  # 3 Hz bin belongs to loco only


def band_powers(x):
    """x: [..., 128] in mg. Returns (power_loco, power_freeze), same leading shape."""
    x = x - x.mean(axis=-1, keepdims=True)
    p = np.abs(np.fft.rfft(x, axis=-1)) ** 2 / WIN
    return p[..., _loco].sum(-1), p[..., _frz].sum(-1)


def freeze_index(x):
    """x: [..., 128] in mg. Returns (fi, log10 power)."""
    pl, pf = band_powers(x)
    return np.log((pf + EPS) / (pl + EPS)), np.log10(pl + pf + EPS)
