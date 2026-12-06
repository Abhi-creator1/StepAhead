#!/usr/bin/env python3
"""StepAhead Pi server: tasks 6.4 (episode list) + 6.5 (offline dashboard).

- Listens for the shin node on UDP 5005 (docs/protocol.md), ignores repeated events.
- FREEZE_START -> Uno ALERT,102 ; FREEZE_END -> Uno CLEAR + COUNT,n ; episode saved to pi/episodes.csv
- Uno button (LABEL,false_alarm) -> marks the episode cancelled, sends CANCEL to the ESP32 (UDP 5006).
- Dashboard on http://<pi-ip>:8000 : live freeze probability, link status, battery, episode list.
  Fully offline: no CDN, no web fonts, everything is in this file.
- 7.6 personalised threshold: collects labelled leg probabilities (confirmed freezes, missed freezes,
  false alarms, normal walking), picks the threshold that separates them, sends THRESHOLD to the ESP32.
Run:  python3 pi/stepahead_server.py        (works without the Uno plugged in)
"""
import csv, json, os, socket, threading, time
from collections import deque
from flask import Flask, jsonify, Response

UDP_PORT, ESP_CMD_PORT, WEB_PORT, VISION_PORT = 5005, 5006, 8000, 5007
FRAME_PATH = "/dev/shm/stepahead_cam.jpg"   # written by pi/camera_pose.py
FUSION = True                                 # 6.3: camera cancels leg alarms while the person keeps walking, confirms when hips are stuck
UNO_PORT, BPM = "/dev/ttyACM0", 102
CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "episodes.csv")
LABELS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "labels.csv")
DEFAULT_THRESHOLD, T_MIN, T_MAX = 0.8, 0.3, 0.9

lock = threading.Lock()
S = {"last_rx": 0.0, "esp_ip": None, "p": 0.0, "fi": None, "batt": None, "seq": None,
     "received": 0, "lost": 0, "freezing": False, "uno": False, "threshold": DEFAULT_THRESHOLD, "personal": None,
     "vision": "off", "vision_t": 0.0, "vinfo": {}, "vfreeze_since": None, "last_cue_on": 0.0}
hist = deque(maxlen=60 * 4)          # 60 s of STATUS at 4 Hz: (time, p)
episodes = []                        # dicts: start, end, duration, source, cancelled
seen = deque(maxlen=200)
labels = []                          # dicts: t, kind (freeze / missed / false_alarm / calm_stop), peak_p, how
walk_p = deque(maxlen=4 * 600)       # leg p while the camera sees normal walking (negatives), last 10 min
V = {"stop_t": None, "stop_peak": 0.0, "prev": "off"}   # camera stop tracking for automatic labels
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
uno = None

def save_csv():
    with open(CSV_PATH, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["start", "end", "duration_s", "source", "cancelled"])
        for e in episodes:
            w.writerow([e["start"], e["end"] or "", e["duration"] if e["duration"] is not None else "", e["source"], e["cancelled"]])

def uno_send(line):
    if uno:
        try: uno.write((line + "\n").encode())
        except Exception: pass

def esp_send(msg):
    if S["esp_ip"]:
        sock.sendto(json.dumps(msg).encode(), (S["esp_ip"], ESP_CMD_PORT))

def stamp(): return time.strftime("%H:%M:%S")

def peak_p(since_s):
    t = time.time(); return max((p for ts, p in hist if t - ts <= since_s), default=0.0)

def add_label(kind, pk, how):
    """Call with lock held."""
    labels.append({"t": stamp(), "kind": kind, "peak_p": round(pk, 2), "how": how})
    with open(LABELS_PATH, "a", newline="") as f:
        csv.writer(f).writerow([labels[-1][k] for k in ("t", "kind", "peak_p", "how")])

def load_labels():
    try:
        with open(LABELS_PATH) as f:
            for r in csv.reader(f):
                if len(r) == 4: labels.append({"t": r[0], "kind": r[1], "peak_p": float(r[2]), "how": r[3]})
    except (OSError, ValueError): pass

def pick_threshold():
    """Threshold that best separates this person's freezes from their false alarms and normal walking.
    Positives: confirmed + missed freezes (peak p). Negatives: false alarms, calm stops (peak p) and walking p (95th pct)."""
    pos = [l["peak_p"] for l in labels if l["kind"] in ("freeze", "missed")]
    neg = [l["peak_p"] for l in labels if l["kind"] in ("false_alarm", "calm_stop")]
    if walk_p:
        w = sorted(walk_p); neg.append(w[int(0.95 * (len(w) - 1))])
    if not pos: return None, "needs at least 1 freeze (confirmed or missed)"
    best = None
    for i in range(int(T_MIN * 100), int(T_MAX * 100) + 1):
        t = i / 100
        sens = sum(p >= t for p in pos) / len(pos)
        spec = sum(n < t for n in neg) / len(neg) if neg else 1.0
        target = max(min(pos) - 0.1, (max(neg) if neg else 0) + 0.1)                  # tie: just under this person's weakest freeze
        score = (sens + spec, -abs(t - target))
        if best is None or score > best[0]: best = (score, t, sens, spec)
    _, t, sens, spec = best
    return t, f"{len(pos)} freezes, {len(neg)} non-freezes: catches {sens:.0%}, ignores {spec:.0%}"

def vision_fresh(): return time.time() - S["vision_t"] < 1.5

def check_still_walking(i):
    """Leg alarm, but 1 s later the camera still sees the person walking on: it was not a freeze."""
    time.sleep(1.0)
    if vision_fresh() and S["vision"] == "walking" and S["freezing"] and len(episodes) - 1 == i:
        cancel_last("yes (camera: still walking)")
    elif vision_fresh() and S["vision"] != "walking" and episodes[i]["source"] == "leg":
        episodes[i]["source"] = "leg+camera"; save_csv()

def on_event(kind, msg):
    if kind == "FREEZE_START" and not S["freezing"]:
        S["freezing"] = True
        cam_cued = time.time() - S["last_cue_on"] < 3
        v = S["vision"] if vision_fresh() else "off"
        # The camera can't see a small tremble, but it reliably sees whether the hips still move forward.
        src = "camera" if cam_cued else ("leg+camera" if v in ("freeze", "calm_stop", "standing") else "leg")
        episodes.append({"start": stamp(), "t0": time.time(), "end": None, "duration": None, "source": src, "cancelled": "no"})
        uno_send(f"ALERT,{BPM}")
        if FUSION and not cam_cued and v != "off":
            threading.Thread(target=check_still_walking, args=(len(episodes) - 1,), daemon=True).start()
    elif kind == "FREEZE_END" and S["freezing"]:
        S["freezing"] = False
        e = episodes[-1]; e["end"] = stamp(); e["duration"] = round(time.time() - e["t0"], 1)
        if e["cancelled"] == "no": add_label("freeze", peak_p(e["duration"] + 2), "leg alarm, " + e["source"])
        uno_send("CLEAR"); uno_send(f"COUNT,{sum(1 for x in episodes if x['cancelled'] == 'no')}")
    save_csv()

def cancel_last(reason="yes"):
    with lock:
        if not episodes: return
        e = episodes[-1]
        if e["cancelled"] == "no": add_label("false_alarm", peak_p(time.time() - e["t0"] + 2), "cancel: " + reason)
        e["cancelled"] = reason
        if S["freezing"]:
            S["freezing"] = False; e["end"] = stamp(); e["duration"] = round(time.time() - e["t0"], 1)
        save_csv()
    esp_send({"t": "CANCEL"}); uno_send("CLEAR")

def udp_loop():
    sock.bind(("0.0.0.0", UDP_PORT))
    while True:
        data, (ip, _) = sock.recvfrom(1024)
        try: msg = json.loads(data.decode())
        except ValueError: continue
        kind, seq = msg.get("t", "STATUS"), msg.get("seq")
        with lock:
            S["last_rx"], S["esp_ip"] = time.time(), ip
            if kind == "STATUS":
                if S["seq"] is not None and seq is not None and seq > S["seq"] + 1:
                    S["lost"] += seq - S["seq"] - 1
                S["received"] += 1
                S.update(seq=seq, p=float(msg.get("p", 0)), fi=msg.get("fi"), batt=msg.get("batt"))
                hist.append((time.time(), S["p"]))
            elif (kind, seq) not in seen:
                seen.append((kind, seq)); on_event(kind, msg)

def vision_loop():
    vs = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); vs.bind(("127.0.0.1", VISION_PORT))
    while True:
        data, _ = vs.recvfrom(512)
        try: msg = json.loads(data.decode())
        except ValueError: continue
        now = time.time()
        with lock:
            S["vision"], S["vision_t"] = msg.get("state", "off"), now
            S["vinfo"] = {k: msg.get(k) for k in ("speed_ms", "cadence", "legs")}
            v, leg_on = S["vision"], now - S["last_rx"] < 1.5
            if v == "walking" and leg_on and not S["freezing"]: walk_p.append(S["p"])
            stopped = v in ("calm_stop", "freeze")
            if stopped and V["prev"] == "walking": V["stop_t"], V["stop_peak"] = now, 0.0
            if stopped and V["stop_t"] and leg_on: V["stop_peak"] = max(V["stop_peak"], S["p"])
            if not stopped and V["stop_t"]:        # stop period ended: label it
                if now - V["stop_t"] >= 1.5 and leg_on and not S["freezing"]:
                    pk = max(V["stop_peak"], peak_p(now - V["stop_t"]))
                    if pk >= T_MIN and pk < S["threshold"] and now - S.get("missed_t", 0) > 10: add_label("missed", pk, "camera: hips stuck, leg below threshold")
                    elif pk < T_MIN: add_label("calm_stop", pk, "camera: calm stop")
                V["stop_t"] = None
            V["prev"] = v
            if S["vision"] == "freeze":
                S["vfreeze_since"] = S["vfreeze_since"] or now
                if episodes and S["freezing"] and episodes[-1]["source"] == "leg": episodes[-1]["source"] = "leg+camera"; save_csv()
                send_cue = FUSION and not S["freezing"] and now - S["vfreeze_since"] > 1.5 and now - S["last_cue_on"] > 3
            else:
                S["vfreeze_since"], send_cue = None, False
            if send_cue: S["last_cue_on"] = now
        if send_cue: esp_send({"t": "CUE_ON"})        # no-movement freeze seen only by the camera

def uno_loop():
    global uno
    while True:
        try:
            import serial
            uno = serial.Serial(UNO_PORT, 115200, timeout=0.5); time.sleep(2); S["uno"] = True
            while True:
                line = uno.readline().decode(errors="ignore").strip()
                if line.startswith("LABEL,false_alarm"): cancel_last()
        except Exception:
            uno, S["uno"] = None, False; time.sleep(3)   # not plugged in yet: retry

app = Flask(__name__)

@app.route("/api/state")
def api_state():
    now = time.time()
    with lock:
        total = S["received"] + S["lost"]
        return jsonify(vision=S["vision"] if vision_fresh() else "off", vinfo=S["vinfo"] if vision_fresh() else {}, fusion=FUSION, link=(now - S["last_rx"]) < 1.5, p=S["p"], fi=S["fi"], batt=S["batt"],
                       freezing=S["freezing"], uno=S["uno"], threshold=S["threshold"], personal=S["personal"],
                       labels=list(reversed(labels[-8:])), n_pos=sum(l["kind"] in ("freeze", "missed") for l in labels),
                       n_neg=sum(l["kind"] in ("false_alarm", "calm_stop") for l in labels), n_walk=len(walk_p),
                       loss=round(100 * S["lost"] / total, 2) if total else 0,
                       hist=[[round(t - now, 2), p] for t, p in hist],
                       episodes=[{k: e[k] for k in ("start", "end", "duration", "source", "cancelled")} for e in reversed(episodes)])

@app.route("/camera.mjpg")
def camera():
    def gen():
        last = 0
        while True:
            try:
                m = os.path.getmtime(FRAME_PATH)
                if m != last:
                    last = m
                    with open(FRAME_PATH, "rb") as f: jpg = f.read()
                    yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            except OSError: pass
            time.sleep(0.05)
    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")

@app.route("/api/missed", methods=["POST"])
def api_missed():
    """Operator: 'that was a freeze and the leg did not cue' -> positive label from the last 6 s."""
    with lock: add_label("missed", peak_p(6), "button"); S["missed_t"] = time.time(); n = len(labels)
    return jsonify(ok=True, labels=n)

@app.route("/api/personalise", methods=["POST"])
def api_personalise():
    with lock: t, why = pick_threshold()
    if t is None: return jsonify(ok=False, why=why)
    with lock: S["threshold"], S["personal"] = t, why
    esp_send({"t": "THRESHOLD", "v": t})
    return jsonify(ok=True, threshold=t, why=why)

@app.route("/api/reset_threshold", methods=["POST"])
def api_reset_threshold():
    with lock: S["threshold"], S["personal"] = DEFAULT_THRESHOLD, None
    esp_send({"t": "THRESHOLD", "v": DEFAULT_THRESHOLD})
    return jsonify(ok=True)

@app.route("/api/clear_labels", methods=["POST"])
def api_clear_labels():
    with lock:
        labels.clear(); walk_p.clear()
        try: os.remove(LABELS_PATH)
        except OSError: pass
    return jsonify(ok=True)

@app.route("/api/cancel", methods=["POST"])
def api_cancel():
    cancel_last(); return jsonify(ok=True)

PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>StepAhead</title><style>
:root{--ink:#14171c;--mute:#5a6370;--red:#c8102e;--green:#1a7f37;--rule:#dde2e8;--tint:#f3f6f9}
body{margin:0;font:16px/1.5 system-ui,sans-serif;color:var(--ink);background:#fff}
header{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:center;padding:16px 20px;border-bottom:1px solid var(--rule)}
h1{font-size:24px;margin:0;letter-spacing:-.02em}.pill{padding:4px 12px;border-radius:14px;font-weight:700;font-size:14px;background:var(--tint)}
.ok{color:var(--green)}.bad{color:var(--red)}main{padding:16px 20px;max-width:1500px;display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:24px}@media(max-width:900px){main{grid-template-columns:1fr}}
.cam img{width:100%;border-radius:8px;background:#111;aspect-ratio:4/3;object-fit:contain}
#state{font-size:40px;font-weight:800;margin:4px 0 8px}#state.frz{color:var(--red)}
canvas{width:100%;height:260px;border:1px solid var(--rule);border-radius:8px}
table{border-collapse:collapse;width:100%;margin-top:8px}td,th{text-align:left;padding:6px 8px;border-bottom:1px solid var(--rule)}
button{font:700 15px system-ui;padding:8px 16px;border-radius:8px;border:2px solid var(--red);background:#fff;color:var(--red);cursor:pointer}
.mute{color:var(--mute);font-size:14px}</style></head><body>
<header><h1>StepAhead</h1><span class="pill" id="link">Leg: -</span><span class="pill" id="unoS">Base: -</span>
<span class="pill" id="batt">Battery: -</span><span class="pill" id="loss">Loss: -</span><span class="pill" id="vis">Camera: -</span></header>
<main><div><div id="state">Waiting for the leg sensor...</div>
<div class="mute">Freeze probability, last 60 s (dashed line: cue threshold)</div><canvas id="c" width="1000" height="260"></canvas>
<p><button onclick="fetch('/api/cancel',{method:'POST'})">False alarm: cancel</button>
<button onclick="fetch('/api/missed',{method:'POST'})" style="border-color:#1d5f8a;color:#1d5f8a">Missed freeze</button></p>
<div style="background:var(--tint);border-radius:8px;padding:10px 14px;margin:10px 0"><b>Threshold <span id="thr"></span></b> <span id="pers" class="mute"></span><br>
<span class="mute" id="lab"></span><br>
<button onclick="pers()" style="border-color:var(--green);color:var(--green);margin-top:6px">Personalise</button>
<button onclick="fetch('/api/reset_threshold',{method:'POST'})" style="border-color:var(--mute);color:var(--mute)">Reset to 0.80</button>
<button onclick="if(confirm('Delete all labels?'))fetch('/api/clear_labels',{method:'POST'})" style="border-color:var(--mute);color:var(--mute)">Clear labels</button>
<div id="pmsg" class="mute"></div><table id="lt" style="font-size:14px"></table></div>
<h2>Episodes <span id="n" class="mute"></span></h2>
<table><thead><tr><th>Start</th><th>End</th><th>Duration (s)</th><th>Source</th><th>Cancelled</th></tr></thead><tbody id="ep"></tbody></table>
<p class="mute">Runs fully offline on the Raspberry Pi. Prototype, not a medical device.</p></div>
<div class="cam"><h2 style="margin-top:0">Camera</h2><img src="/camera.mjpg" alt="Live camera with pose"><p id="vinfo" style="font-size:20px;font-weight:700;margin:8px 0"></p><p class="mute">Frames are processed in memory and never stored.</p></div></main>
<script>
const c=document.getElementById('c'),g=c.getContext('2d');
function draw(s){const W=c.width,H=c.height;g.clearRect(0,0,W,H);
 g.strokeStyle='#dde2e8';g.lineWidth=1;for(let i=0;i<=4;i++){const y=H-i*H/4;g.beginPath();g.moveTo(0,y);g.lineTo(W,y);g.stroke()}
 g.setLineDash([8,6]);g.strokeStyle='#c8102e';const ty=H-s.threshold*H;g.beginPath();g.moveTo(0,ty);g.lineTo(W,ty);g.stroke();g.setLineDash([]);
 g.strokeStyle='#1d5f8a';g.lineWidth=3;g.beginPath();s.hist.forEach((h,i)=>{const x=W+h[0]/60*W,y=H-h[1]*H;i?g.lineTo(x,y):g.moveTo(x,y)});g.stroke()}
async function pers(){const r=await (await fetch('/api/personalise',{method:'POST'})).json();document.getElementById('pmsg').textContent=r.ok?('Sent THRESHOLD '+r.threshold.toFixed(2)+' to the leg ('+r.why+')'):('Not yet: '+r.why)}
function set(id,txt,ok){const e=document.getElementById(id);e.textContent=txt;e.className='pill '+(ok?'ok':'bad')}
async function tick(){try{const s=await (await fetch('/api/state')).json();
 set('link',s.link?'Leg: connected':'Leg: no signal',s.link);set('unoS',s.uno?'Base: connected':'Base: not connected',s.uno);
 const v=s.vinfo||{};document.getElementById('vinfo').textContent=v.speed_ms==null?'':`Speed ${v.speed_ms} m/s · Cadence ${v.cadence} steps/min · Legs ${v.legs}`;set('vis','Camera: '+s.vision.replace('_',' '),s.vision!=='off'&&s.vision!=='freeze');set('batt','Battery: '+(s.batt??'-')+'%',(s.batt??100)>20);set('loss','Loss: '+s.loss+'%',s.loss<1);
 const st=document.getElementById('state');st.textContent=!s.link?'Leg sensor offline':s.freezing?'FREEZE: cueing':'Walking normally';st.className=s.freezing?'frz':'';
 document.getElementById('thr').textContent=s.threshold.toFixed(2)+(s.personal?' (personalised)':' (default)');document.getElementById('pers').textContent=s.personal||'';
 document.getElementById('lab').textContent=`Labels: ${s.n_pos} freezes, ${s.n_neg} false alarms / calm stops, ${s.n_walk} walking samples`;
 document.getElementById('lt').innerHTML=s.labels.map(l=>`<tr><td>${l.t}</td><td>${l.kind.replace('_',' ')}</td><td>peak ${l.peak_p.toFixed(2)}</td><td>${l.how}</td></tr>`).join('');
 draw(s);document.getElementById('n').textContent='('+s.episodes.filter(e=>e.cancelled==='no').length+' real, '+s.episodes.length+' total)';
 document.getElementById('ep').innerHTML=s.episodes.map(e=>`<tr><td>${e.start}</td><td>${e.end??''}</td><td>${e.duration??''}</td><td>${e.source}</td><td>${e.cancelled}</td></tr>`).join('');
}catch(e){set('link','Pi not reachable',false)}}
setInterval(tick,250);tick();
</script></body></html>"""

@app.route("/")
def index(): return Response(PAGE, mimetype="text/html")

if __name__ == "__main__":
    load_labels()
    threading.Thread(target=udp_loop, daemon=True).start()
    threading.Thread(target=uno_loop, daemon=True).start()
    threading.Thread(target=vision_loop, daemon=True).start()
    print(f"Dashboard: http://<pi-ip>:{WEB_PORT}   (UDP {UDP_PORT}, Uno {UNO_PORT})")
    app.run(host="0.0.0.0", port=WEB_PORT, threaded=True)
