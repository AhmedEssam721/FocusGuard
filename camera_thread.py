"""
camera_thread.py
================
Runs the webcam capture and face analysis on a background thread so the
UI never freezes waiting for a camera frame.

Team member responsible: _______________

MediaPipe version note
----------------------
This file targets mediapipe >= 0.10 (the new Tasks API).
The old `mp.solutions.face_mesh` was removed in 0.10.
We now use `mediapipe.tasks.python.vision.FaceLandmarker` with VIDEO mode,
and download the required .task model file automatically on first run.

Thread safety
-------------
self.frame is shared between this thread and the UI thread.
Always wrap access with `with self.lock:`.
"""

import os
import math
import threading
import urllib.request

import cv2
import mediapipe as mp
from mediapipe.tasks.python          import vision as mp_vision
from mediapipe.tasks.python.core     import base_options as mp_base
from mediapipe.tasks.python.vision   import FaceLandmarker, FaceLandmarkerOptions, RunningMode

from constants    import LEFT_EYE, RIGHT_EYE, NOSE_TIP
from eye_tracking import get_average_ear, eyes_are_closed
from head_pose    import estimate_head_pose, is_looking_away


# ─── Model download ──────────────────────────────────────────────────────────

MODEL_URL  = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_landmarker/face_landmarker/float16/1/face_landmarker.task"
)
MODEL_PATH = os.path.join(os.path.dirname(__file__), "face_landmarker.task")


def _ensure_model():
    """Download the face landmarker model file if it isn't already present."""
    if os.path.exists(MODEL_PATH):
        return
    print("[FocusGuard] Downloading face landmarker model (~5 MB)...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    print("[FocusGuard] Model downloaded.")


# ─── Camera Thread ────────────────────────────────────────────────────────────

class CameraThread(threading.Thread):
    """
    Background thread: webcam -> MediaPipe -> overlays -> shared frame.

    Parameters passed in from the main app (via _AppProxy)
    -------------------------------------------------------
    app.yaw_threshold : float  from UI slider
    app.grace_period  : float  from UI slider
    app.wage          : float  from UI slider
    app.fsm           : FocusStateMachine instance
    """

    def __init__(self, app):
        super().__init__(daemon=True)
        self.app     = app
        self.running = False
        self.frame   = None             # latest annotated RGB frame (or None)
        self.lock    = threading.Lock() # guards self.frame

    # ── Main loop ─────────────────────────────────────────────────────────────

    def run(self):
        _ensure_model()

        options = FaceLandmarkerOptions(
            base_options          = mp_base.BaseOptions(model_asset_path=MODEL_PATH),
            running_mode          = RunningMode.VIDEO,
            num_faces             = 1,
            min_face_detection_confidence = 0.5,
            min_face_presence_confidence  = 0.5,
            min_tracking_confidence       = 0.5,
        )

        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        self.running = True
        timestamp_ms = 0

        with FaceLandmarker.create_from_options(options) as landmarker:
            while self.running:
                ok, bgr_frame = cap.read()
                if not ok:
                    continue

                h, w = bgr_frame.shape[:2]

                # MediaPipe Tasks API needs an mp.Image
                rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
                mp_image  = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=rgb_frame,
                )

                # Detect — VIDEO mode requires a monotonically increasing timestamp
                timestamp_ms += 33   # ~30 fps
                result = landmarker.detect_for_video(mp_image, timestamp_ms)

                # Defaults when no face detected
                on_screen     = False
                yaw_val       = 0.0
                pitch_val     = 0.0
                ear_val       = 0.0
                face_detected = False

                if result.face_landmarks:
                    # result.face_landmarks[0] is a list of NormalizedLandmark
                    lm            = result.face_landmarks[0]
                    face_detected = True

                    ear_val            = get_average_ear(lm, w, h)
                    yaw_val, pitch_val = estimate_head_pose(lm, w, h)

                    closed    = eyes_are_closed(lm, w, h)
                    away      = is_looking_away(yaw_val, pitch_val, self.app.yaw_threshold)
                    on_screen = not closed and not away

                    self._draw_overlays(bgr_frame, lm, w, h, on_screen, yaw_val)

                # Advance focus state machine
                self.app.fsm.tick(on_screen, self.app.grace_period, self.app.wage)

                # Expose data to UI thread
                self.app.face_detected = face_detected
                self.app.yaw           = yaw_val
                self.app.pitch         = pitch_val
                self.app.ear           = ear_val
                self.app.on_screen     = on_screen

                annotated_rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
                with self.lock:
                    self.frame = annotated_rgb

        cap.release()

    # ── Overlay drawing ──────────────────────────────────────────────────────

    def _draw_overlays(self, frame, lm, w, h, on_screen, yaw):
        """Draw eye contours, nose dot, gaze arrow, and HUD text."""
        color = (0, 255, 136) if on_screen else (255, 51, 102)

        # Eye contours
        for eye_indices in [LEFT_EYE, RIGHT_EYE]:
            pts = [(int(lm[i].x * w), int(lm[i].y * h)) for i in eye_indices]
            for i in range(len(pts)):
                cv2.line(frame, pts[i], pts[(i + 1) % len(pts)], color, 1)

        # Nose tip dot
        nx = int(lm[NOSE_TIP].x * w)
        ny = int(lm[NOSE_TIP].y * h)
        cv2.circle(frame, (nx, ny), 4, color, -1)

        # Gaze direction arrow
        arrow_len = int(abs(yaw) * 1.5)
        ax = nx + int(math.copysign(arrow_len, yaw))
        cv2.arrowedLine(frame, (nx, ny), (ax, ny), color, 2, tipLength=0.3)

        # HUD text
        cv2.putText(
            frame,
            f"YAW: {yaw:+.1f}  PITCH: {self.app.pitch:+.1f}  EAR: {self.app.ear:.2f}",
            (10, h - 30),
            cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1,
        )

    # ── Shutdown ─────────────────────────────────────────────────────────────

    def stop(self):
        self.running = False