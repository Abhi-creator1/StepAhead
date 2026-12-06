#!/usr/bin/env python3
"""Stand-in for the ESP32 shin node (tests for 2.5 / 6.5 / 7.6).
Every 20 s: 12 s normal walking (p about 0.05), then a freeze, then recovery.
Freezes alternate: STRONG (p about 0.9) and WEAK (p about 0.6, a smaller tremble the default 0.80 misses).
Like the real firmware it decides the cue itself: FREEZE_START when p is over the threshold twice in a row,
FREEZE_END when p is under 0.3 four times in a row. It listens on UDP 5006 for THRESHOLD / CANCEL from the Pi.
Run on the Pi (simplest, no firewall issues):  python3 ~/StepAhead/pi/fake_shin.py
Run on the laptop:                             python pi\\fake_shin.py 10.42.0.1
"""
import json, random, socket, sys, time

ip = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 5006)); sock.setblocking(False)       # commands from the Pi arrive here
send = lambda m: sock.sendto(json.dumps(m).encode(), (ip, 5005))
seq, t0, cueing, above, below, thr, cancelled_until = 0, time.time(), False, 0, 0, 0.80, 0
print(f"fake shin -> {ip}:5005, threshold {thr:.2f}", flush=True)
while True:
    while True:                                              # read Pi commands
        try: data, _ = sock.recvfrom(256)
        except BlockingIOError: break
        try: m = json.loads(data.decode())
        except ValueError: continue
        if m.get("t") == "THRESHOLD": thr = float(m["v"]); print(f"THRESHOLD -> {thr:.2f}", flush=True)
        elif m.get("t") == "CANCEL": cancelled_until = time.time() + 5; print("CANCEL", flush=True)
    seq += 1
    cyc, ph = divmod(time.time() - t0, 20)
    top = 0.9 if cyc % 2 == 0 else 0.62                      # strong / weak freeze
    if ph < 12:   p = random.uniform(0.0, 0.12)
    elif ph < 13: p = 0.1 + (ph - 12) * (top - 0.1) + random.uniform(-0.04, 0.04)
    elif ph < 18: p = top + random.uniform(-0.06, 0.06)
    else:         p = max(0.0, top - (ph - 18) * top / 2 + random.uniform(-0.04, 0.04))
    p = round(min(max(p, 0.0), 1.0), 2)
    fi = round(-2.5 + 4 * p + random.uniform(-0.3, 0.3), 1)
    send({"t": "STATUS", "seq": seq, "p": p, "fi": fi, "batt": 87})
    above = above + 1 if p > thr else 0
    below = below + 1 if p < 0.3 else 0
    if not cueing and above >= 2 and time.time() > cancelled_until:
        cueing = True; print(f"FREEZE_START p={p}", flush=True)
        for _ in range(3): send({"t": "FREEZE_START", "seq": seq, "p": p})
    elif cueing and (below >= 4 or time.time() < cancelled_until):
        cueing = False; print(f"FREEZE_END p={p}", flush=True)
        for _ in range(3): send({"t": "FREEZE_END", "seq": seq, "p": p})
    time.sleep(0.25)
