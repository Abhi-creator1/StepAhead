#!/usr/bin/env python3
"""StepAhead camera side (tasks 6.1 + 6.2, and the live view on the dashboard).

Runs the Hailo pose model on the Pi camera (hailo-apps pipeline), and for the main person:
- draws hips, knees and ankles on the frame and saves it about 10x per second to /dev/shm for the dashboard,
- tracks the hip centre over time and decides: walking / calm_stop / freeze / no_person,
- sends {"t":"VISION","state":...} 4x per second to the StepAhead server (UDP 5007).
Frames stay in memory and are never stored (rule 8.8).

Run from SSH (no VNC, no window: the only view is the dashboard):
    cd ~/hailo-apps && source setup_env.sh
    python ~/StepAhead/pi/camera_pose.py --input rpi
Add --show-window to also get Hailo's own video window (needs a screen or VNC).
"""
import json, socket, sys, time, os, threading
from statistics import pstdev
from collections import deque
os.environ["GST_PLUGIN_FEATURE_RANK"] = "vaapidecodebin:NONE"
import gi
gi.require_version("Gst", "1.0")
import cv2, hailo
from hailo_apps.python.pipeline_apps.pose_estimation.pose_estimation_pipeline import GStreamerPoseEstimationApp
from hailo_apps.python.core.common.buffer_utils import get_caps_from_pad, get_numpy_from_buffer
from hailo_apps.python.core.gstreamer.gstreamer_app import app_callback_class

# ---- tuning (in frame widths per second, measured on the hip centre) ----
WALK_SPEED = 0.06      # faster than this = walking
STOP_SPEED = 0.025     # slower than this = hips not advancing
DEPTH_WALK = 0.10       # body size changing >10%/s = walking toward/away from the camera
DEPTH_STOP = 0.05       # body size changing >5%/s = not stopped
FREEZE_HOLD = 1.0      # s the legs must keep wobbling with hips stuck before it counts as freeze (filters turns)
STOP_TIME = 0.7        # s of no advance after walking before we call it a stop
LEG_MOVE = 0.012       # knee/ankle wobble around the hips over 1 s (std, frame units) above this = legs moving in place (tremble/shuffle)
FRAME_PATH = "/dev/shm/stepahead_cam.jpg"
M_PER_WIDTH = 3.4      # metres of floor the frame width covers at the walkway: 6.1 tape test, 3 m = hip x 0.05..0.93
VIEW_W, VIEW_FPS, JPEG_Q = 480, 8, 60   # dashboard view: small and light so the pose pipeline never waits
SERVER = ("127.0.0.1", 5007)

KP = {"l_hip": 11, "r_hip": 12, "l_knee": 13, "r_knee": 14, "l_ankle": 15, "r_ankle": 16}
BONES = [("l_hip", "r_hip"), ("l_hip", "l_knee"), ("l_knee", "l_ankle"), ("r_hip", "r_knee"), ("r_knee", "r_ankle")]

class State(app_callback_class):
    def __init__(self):
        super().__init__()
        self.hips = deque()          # (t, x, y) normalised hip centre
        self.size = deque()          # (t, person box height): grows/shrinks when walking toward/away from the camera
        self.legs = deque()          # (t, [y of knees+ankles])
        self.was_walking = False
        self.stop_since = None
        self.state = "no_person"
        self.last_send = 0
        self.last_frame = 0
        self.ankle_sign, self.steps = 0, deque()   # step times from left/right ankle crossings
        self.jitter = 0.0; self.speed = 0.0; self.wobble_since = None; self.depth = 0.0
        self.walk0 = None; self.last_walk = 0.0   # whole-walk average speed (6.1 calibration)
        self.n_cb = self.n_view = self.n_people = 0; self.t_stats = time.time(); self.cb_ms = 0.0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.pending = None                 # (small RGB frame, state) for the writer thread
        self.ready = threading.Event()
        threading.Thread(target=writer, args=(self,), daemon=True).start()

def writer(s):
    """Encodes and saves the view in its own thread, so the camera pipeline is never slowed down."""
    while True:
        s.ready.wait(); s.ready.clear()
        item, s.pending = s.pending, None
        if item is None: continue
        small, state, info = item
        img = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)
        cv2.putText(img, state.upper(), (12, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255) if state == "freeze" else (0, 160, 0), 2)
        info, _, walk = info.partition("|")
        cv2.putText(img, info, (12, img.shape[0] - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.putText(img, walk, (12, 64), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
        ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q])
        if ok:
            tmp = FRAME_PATH + ".tmp"
            with open(tmp, "wb") as f: f.write(jpg.tobytes())
            os.replace(tmp, FRAME_PATH)

def wobble(rows):
    """Mean of the 4 strongest knee/ankle channels (x or y, relative to the hips): a tremble often moves only one axis."""
    if len(rows) < 5: return 0.0
    sd = sorted((pstdev(col) for col in zip(*rows)), reverse=True)
    return sum(sd[:4]) / 4

def classify(s, now):
    while s.hips and now - s.hips[0][0] > 1.0: s.hips.popleft()
    while s.legs and now - s.legs[0][0] > 1.0: s.legs.popleft()
    while s.size and now - s.size[0][0] > 1.0: s.size.popleft()
    if len(s.hips) < 5: return "no_person", 0.0
    (t0, x0, _), (t1, x1, _) = s.hips[0], s.hips[-1]
    speed = s.speed = abs(x1 - x0) / max(t1 - t0, 1e-3)     # s.speed: sideways speed only, for the m/s display
    # toward/away from the camera: relative change of body size per second (mean of first/last 3 boxes, to smooth noise)
    h0 = sum(h for _, h in list(s.size)[:3]) / 3 if len(s.size) >= 6 else 0
    h1 = sum(h for _, h in list(s.size)[-3:]) / 3 if len(s.size) >= 6 else 0
    s.depth = abs(h1 - h0) / max(h0, 1e-3) / max(s.size[-1][0] - s.size[0][0], 1e-3) if h0 else 0.0
    if s.depth > DEPTH_WALK: speed = max(speed, WALK_SPEED + 0.01)          # walking toward/away counts as walking
    elif s.depth > DEPTH_STOP: speed = max(speed, STOP_SPEED + 0.001)       # still drifting in depth: not stopped yet
    ys = [l for _, l in s.legs]
    # wobble: std over the last second of each knee/ankle x and y, measured relative to the hip centre (body sway removed)
    jitter = wobble(ys)
    s.jitter = jitter
    if speed > WALK_SPEED:
        s.was_walking, s.stop_since, s.wobble_since = True, None, None
        return "walking", speed
    if speed < STOP_SPEED:
        s.stop_since = s.stop_since or now
        if now - s.stop_since >= STOP_TIME:
            since = [l for t, l in s.legs if t >= s.stop_since]       # only after the hips stopped: the last steps don't count
            if len(since) >= 5: s.jitter = jitter = wobble(since)
            if jitter > LEG_MOVE:
                s.wobble_since = s.wobble_since or now
                if now - s.wobble_since >= FREEZE_HOLD: return "freeze", speed   # hips stuck, legs trembling for a while
                return s.state, speed                                            # wait: a turn or a step resolves within FREEZE_HOLD
            s.wobble_since = None
            return ("calm_stop" if s.was_walking else "standing"), speed
    return s.state, speed

def callback(element, buffer, s):
    if buffer is None: return
    now = time.time()
    s.n_cb += 1
    if now - s.t_stats >= 2:
        dt = now - s.t_stats
        print(f"[stats] pose {s.n_cb/dt:4.1f} fps | view {s.n_view/dt:3.1f} fps | person in {100*s.n_people/max(s.n_cb,1):3.0f}% | callback {s.cb_ms/max(s.n_cb,1):5.1f} ms | state {s.state} | hip {s.speed:.3f} w/s = {s.speed*M_PER_WIDTH:.2f} m/s | legs {s.jitter*1000:.0f} | {len(s.steps)*12} steps/min", flush=True)
        s.n_cb = s.n_view = s.n_people = 0; s.cb_ms = 0.0; s.t_stats = now
    fmt, w, h = get_caps_from_pad(element.get_static_pad("src"))
    want_frame = now - s.last_frame > 1.0 / VIEW_FPS and s.pending is None and fmt and w and h
    frame = None
    if want_frame:
        vh = int(VIEW_W * h / w)
        frame = cv2.resize(get_numpy_from_buffer(buffer, fmt, w, h), (VIEW_W, vh), interpolation=cv2.INTER_NEAREST)
        w, h = VIEW_W, vh                     # draw in view coordinates

    roi = hailo.get_roi_from_buffer(buffer)
    people = [d for d in roi.get_objects_typed(hailo.HAILO_DETECTION) if d.get_label() == "person"]
    main = max(people, key=lambda d: d.get_bbox().width() * d.get_bbox().height(), default=None)
    if main is not None:
        s.n_people += 1
        lm = main.get_objects_typed(hailo.HAILO_LANDMARKS)
        if lm:
            b, pts = main.get_bbox(), lm[0].get_points()
            P = {k: (pts[i].x() * b.width() + b.xmin(), pts[i].y() * b.height() + b.ymin()) for k, i in KP.items()}
            hx, hy = (P["l_hip"][0] + P["r_hip"][0]) / 2, (P["l_hip"][1] + P["r_hip"][1]) / 2
            s.hips.append((now, hx, hy)); s.size.append((now, b.height()))
            s.legs.append((now, [v for k in ("l_knee", "r_knee", "l_ankle", "r_ankle") for v in (P[k][0] - hx, P[k][1] - hy)]))
            sign = 1 if P["l_ankle"][0] > P["r_ankle"][0] else -1          # ankles swap order once per step
            if s.ankle_sign and sign != s.ankle_sign: s.steps.append(now)
            s.ankle_sign = sign
            if frame is not None:
                for a, c in BONES:
                    cv2.line(frame, (int(P[a][0] * w), int(P[a][1] * h)), (int(P[c][0] * w), int(P[c][1] * h)), (0, 200, 255), 3)
                for k in P: cv2.circle(frame, (int(P[k][0] * w), int(P[k][1] * h)), 5, (255, 60, 60), -1)
    prev = s.state
    s.state, speed = classify(s, now)
    if s.state == "walking":
        if s.walk0 is None: s.walk0 = [(t, x) for t, x, _ in s.hips]   # path, incl. the second before walking was detected
        elif s.hips: s.walk0.append((s.hips[-1][0], s.hips[-1][1]))
    elif prev == "walking" and s.walk0:
        path = s.walk0 + [(t, x) for t, x, _ in s.hips if t > s.walk0[-1][0]]
        xa, xb = path[0][1], path[-1][1]
        moving = [t for t, x in path if abs(x - xa) > 0.01 and abs(x - xb) > 0.01]   # drop standing time at both ends
        if len(moving) > 2 and moving[-1] - moving[0] > 1.0:
            s.last_walk = abs(xb - xa) / (moving[-1] - moving[0]) * M_PER_WIDTH
            print(f"[walk] {abs(xb - xa) * M_PER_WIDTH:.2f} m in {moving[-1] - moving[0]:.2f} s = {s.last_walk:.2f} m/s", flush=True)
        s.walk0 = None
    while s.steps and now - s.steps[0] > 5: s.steps.popleft()

    if frame is not None:
        s.last_frame = now
        info = f"{s.speed * M_PER_WIDTH:.2f} m/s  {len(s.steps) * 12} steps/min  legs {s.jitter*1000:.0f}|hip x {s.hips[-1][1] if s.hips else 0:.2f}   last walk {s.last_walk:.2f} m/s"
        s.pending = (frame, s.state, info); s.ready.set(); s.n_view += 1
    if now - s.last_send > 0.25:
        s.last_send = now
        s.sock.sendto(json.dumps({"t": "VISION", "state": s.state, "speed_ms": round(s.speed * M_PER_WIDTH, 2),
                                  "cadence": len(s.steps) * 12, "legs": round(s.jitter * 1000)}).encode(), SERVER)
    s.cb_ms += (time.time() - now) * 1000

class HeadlessPoseApp(GStreamerPoseEstimationApp):
    """Same Hailo pose pipeline, but the video goes to a fakesink instead of a window.
    A window on a Pi with no screen attached gets throttled and stalls the whole pipeline."""
    def get_pipeline_string(self):
        p = super().get_pipeline_string()
        if not SHOW_WINDOW:
            p = p.replace(f"video-sink={self.video_sink}", "video-sink=fakesink").replace("sync=true", "sync=false")
        return p

SHOW_WINDOW = "--show-window" in sys.argv
if SHOW_WINDOW: sys.argv.remove("--show-window")

if __name__ == "__main__":
    st = State()
    HeadlessPoseApp(callback, st).run()
