#!/usr/bin/env python3
"""StepAhead task 2.6: Pi <-> Uno R4 over USB serial (see docs/protocol.md).

Interactive test: type ALERT,102 / CLEAR / COUNT,3 and press Enter; lines from the
Uno (e.g. LABEL,false_alarm from the button) are printed as they arrive.
Run:  python3 pi/uno_link.py            (port defaults to /dev/ttyACM0)
"""
import sys, threading, time
import serial  # sudo apt install -y python3-serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"

class Uno:
    def __init__(self, port=PORT, baud=115200):
        self.ser = serial.Serial(port, baud, timeout=0.2)
        time.sleep(2)  # the Uno may reset when the port opens
        self.ser.reset_input_buffer()

    def send(self, line):
        self.ser.write((line.strip() + "\n").encode())

    def alert(self, bpm=102): self.send(f"ALERT,{bpm}")
    def clear(self): self.send("CLEAR")
    def count(self, n): self.send(f"COUNT,{n}")

    def read_line(self):
        raw = self.ser.readline()
        return raw.decode(errors="ignore").strip() if raw else None

def main():
    uno = Uno()
    print(f"Connected to {PORT}. Type ALERT,102 / CLEAR / COUNT,3 (Ctrl+C to quit).")
    def reader():
        while True:
            line = uno.read_line()
            if line: print(f"\n<- Uno: {line}")
    threading.Thread(target=reader, daemon=True).start()
    try:
        while True:
            cmd = input("-> ")
            if cmd.strip(): uno.send(cmd)
    except (KeyboardInterrupt, EOFError):
        print()

if __name__ == "__main__":
    main()
