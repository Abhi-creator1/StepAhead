#!/usr/bin/env python3
"""Stand-in for the ESP32 until Piyush's firmware is ready (test for task 2.5).
Sends STATUS 4x per second, and a fake freeze every 15 s (each event sent 3x).
Run on the laptop:  python fake_shin.py <pi-ip>     (or on the Pi: python3 pi/fake_shin.py 127.0.0.1)
"""
import json, random, socket, sys, time

ip = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
seq, t0 = 0, time.time()
while True:
    seq += 1
    p = round(random.uniform(0.0, 0.1), 2)
    sock.sendto(json.dumps({"t": "STATUS", "seq": seq, "p": p, "fi": round(random.uniform(-3, 0), 1), "batt": 87}).encode(), (ip, 5005))
    phase = int(time.time() - t0) % 15
    if phase == 10 and seq % 4 == 0:
        ev = {"t": "FREEZE_START", "seq": seq, "p": 0.91}
    elif phase == 13 and seq % 4 == 0:
        ev = {"t": "FREEZE_END", "seq": seq, "p": 0.12}
    else:
        ev = None
    if ev:
        for _ in range(3): sock.sendto(json.dumps(ev).encode(), (ip, 5005))
    time.sleep(0.25)
