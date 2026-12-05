#!/usr/bin/env python3
"""StepAhead task 2.5: listen for shin-node packets on UDP 5005 (see docs/protocol.md).

Prints every packet, drops repeated events (same seq), counts lost STATUS packets
from seq gaps, and appends events to episodes.csv.
Run:  python3 pi/udp_listener.py          (Ctrl+C prints loss stats)
"""
import csv, json, os, socket, time

PORT = 5005
EPISODES = os.path.join(os.path.dirname(__file__), "episodes.csv")

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", PORT))
    print(f"Listening on UDP {PORT} ...")
    last_seq, received, lost = None, 0, 0
    seen_events = set()
    try:
        while True:
            data, (ip, _) = sock.recvfrom(1024)
            try:
                msg = json.loads(data.decode())
            except ValueError:
                print("bad packet:", data[:80]); continue
            kind = msg.get("t", "STATUS")
            seq = msg.get("seq")
            if kind == "STATUS":
                received += 1
                if last_seq is not None and seq is not None and seq > last_seq + 1:
                    lost += seq - last_seq - 1
                last_seq = seq
                print(f"{time.strftime('%H:%M:%S')} {ip} seq={seq} p={msg.get('p')} fi={msg.get('fi')} batt={msg.get('batt')}")
            else:  # FREEZE_START / FREEZE_END, sent 3x with the same seq
                if (kind, seq) in seen_events:
                    continue
                seen_events.add((kind, seq))
                print(f"*** {kind} seq={seq} p={msg.get('p')}")
                new = not os.path.exists(EPISODES)
                with open(EPISODES, "a", newline="") as f:
                    w = csv.writer(f)
                    if new: w.writerow(["time", "event", "seq", "p"])
                    w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), kind, seq, msg.get("p")])
    except KeyboardInterrupt:
        total = received + lost
        pct = 100 * lost / total if total else 0
        print(f"\nSTATUS received {received}, lost {lost} ({pct:.2f}% loss)")

if __name__ == "__main__":
    main()
