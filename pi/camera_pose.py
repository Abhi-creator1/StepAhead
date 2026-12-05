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
STOP_TIME = 0.7        # s of no advance after walking before we call it a stop
LEG_MOVE = 0.020       # mean ankle/knee jitter (frame heights) above this = legs still moving (tremble/shuffle)
FRAME_PATH = "/dev/shm/stepahead_cam.jpg"
VIEW_W, VIEW_FPS, JPEG_Q = 480, 8, 60   # dashboard view: small and light so the pose pipeline never waits
SERVER = ("127.0.0.1", 5007)

KP = {"l_hip": 11, "r_hip": 12, "l_knee": 13, "r_knee": 14, "l_ankle": 15, "r_ankle": 16}
BONES = [("l_hip", "r_hip"), ("l_hip", "l_knee"), ("l_knee", "l_ankle"), ("r_hip", "r_knee"), ("r_knee", "r_ankle")]

class State(app_callback_class):
    def __init__(self):
        super().__init__()
        self.hips = deque()          # (t, x, y) normalised hip centre
        self.legs = deque()          # (t, [y of knees+ankles])
        self.was_walking = False
        self.stop_since = None
        self.state = "no_person"
        self.last_send = 0
        self.last_frame = 0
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
        small, state = item
        img = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)
        cv2.putText(img, state.upper(), (12, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255) if state == "freeze" else (0, 160, 0), 2)
        ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q])
        if ok:
            tmp = FRAME_PATH + ".tmp"
            with open(tmp, "wb") as f: f.write(jpg.tobytes())
            os.replace(tmp, FRAME_PATH)

def classify(s, now):
    while s.hips and now - s.hips[0][0] > 1.0: s.hips.popleft()
    while s.legs and now - s.legs[0][0] > 1.0: s.legs.popleft()
    if len(s.hips) < 5: return "no_person", 0.0
    (t0, x0, _), (t1, x1, _) = s.hips[0], s.hips[-1]
    speed = abs(x1 - x0) / max(t1 - t0, 1e-3)
    ys = [l for _, l in s.legs]
    jitter = sum(abs(a - b) for p, q in zip(ys, ys[1:]) for a, b in zip(p, q)) / max(len(ys) - 1, 1) / 4
    if speed > WALK_SPEED:
        s.was_walking, s.stop_since = True, None
        return "walking", speed
    if speed < STOP_SPEED:
        s.stop_since = s.stop_since or now
        if now - s.stop_since >= STOP_TIME:
            if jitter > LEG_MOVE: return "freeze", speed            # hips stuck, legs trembling/shuffling
            return ("calm_stop" if s.was_walking else "standing"), speed
    return s.state, speed

def callback(element, buffer, s):
    if buffer is None: return
    now = time.time()
    s.n_cb += 1
    if now - s.t_stats >= 2:
        dt = now - s.t_stats
        print(f"[stats] pose {s.n_cb/dt:4.1f} fps | view {s.n_view/dt:3.1f} fps | person in {100*s.n_people/max(s.n_cb,1):3.0f}% | callback {s.cb_ms/max(s.n_cb,1):5.1f} ms | state {s.state}", flush=True)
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
            s.hips.append((now, hx, hy))
            s.legs.append((now, [P[k][1] for k in ("l_knee", "r_knee", "l_ankle", "r_ankle")]))
            if frame is not None:
                for a, c in BONES:
                    cv2.line(frame, (int(P[a][0] * w), int(P[a][1] * h)), (int(P[c][0] * w), int(P[c][1] * h)), (0, 200, 255), 3)
                for k in P: cv2.circle(frame, (int(P[k][0] * w), int(P[k][1] * h)), 5, (255, 60, 60), -1)
    s.state, speed = classify(s, now)

    if frame is not None:
        s.last_frame = now
        s.pending = (frame, s.state); s.ready.set(); s.n_view += 1
    if now - s.last_send > 0.25:
        s.last_send = now
        s.sock.sendto(json.dumps({"t": "VISION", "state": s.state, "speed": round(speed, 3)}).encode(), SERVER)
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
