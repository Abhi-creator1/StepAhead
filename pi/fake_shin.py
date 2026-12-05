#!/usr/bin/env python3
"""Stand-in for the ESP32 until Piyush's firmware is ready (test for 2.5 / 6.5).
Every 20 s: 12 s normal walking (p about 0.05), a 1 s rise, then a 5 s freeze with p about 0.9
(FREEZE_START / FREEZE_END events, each sent 3x), then a 2 s fall.
Run on the laptop:  python pi\\fake_shin.py 10.42.0.1
"""
import json, random, socket, sys, time

ip = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
send = lambda m: sock.sendto(json.dumps(m).encode(), (ip, 5005))
seq, t0, freezing = 0, time.time(), False
while True:
    seq += 1
    ph = (time.time() - t0) % 20
    if ph < 12:   p = random.uniform(0.0, 0.12)
    elif ph < 13: p = 0.1 + (ph - 12) * 0.75 + random.uniform(-0.05, 0.05)   # rising
    elif ph < 18: p = random.uniform(0.82, 0.97)                               # freeze
    else:         p = max(0.0, 0.9 - (ph - 18) * 0.45 + random.uniform(-0.05, 0.05))
    p = round(min(max(p, 0.0), 1.0), 2)
    fi = round(-2.5 + 4 * p + random.uniform(-0.3, 0.3), 1)
    send({"t": "STATUS", "seq": seq, "p": p, "fi": fi, "batt": 87})
    if 13 <= ph < 18 and not freezing:
        freezing = True
        for _ in range(3): send({"t": "FREEZE_START", "seq": seq, "p": p})
    elif ph >= 18 and freezing:
        freezing = False
        for _ in range(3): send({"t": "FREEZE_END", "seq": seq, "p": p})
    time.sleep(0.25)
