"""
constants.py
============
All shared constants used across FocusGuard modules.

Team member responsible: _______________

Sections
--------
- MediaPipe landmark indices (which face points to read)
- Tuning thresholds (EAR, max events)
- UI colour palette (cyberpunk theme)
"""

# ─── MediaPipe Face Mesh — landmark indices ────────────────────────────────────
# Each number is an index into the 468-point MediaPipe face mesh.
# Visualisation: https://developers.google.com/mediapipe/solutions/vision/face_landmarker

# Full eye contour (used for drawing overlays on the camera feed)
LEFT_EYE  = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
RIGHT_EYE = [33,   7,  163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]

# 6-point EAR subset: [left-corner, top1, top2, right-corner, bottom1, bottom2]
LEFT_EAR_PTS  = [362, 385, 387, 263, 373, 380]
RIGHT_EAR_PTS = [33,  160, 158, 133, 153, 144]

# Head pose reference landmarks
NOSE_TIP    = 1
CHIN        = 152
LEFT_EYE_L  = 263   # outer corner of left eye
RIGHT_EYE_R = 33    # outer corner of right eye
LEFT_MOUTH  = 287
RIGHT_MOUTH = 57

# ─── Detection thresholds ──────────────────────────────────────────────────────

EAR_CLOSED_THRESHOLD = 0.18   # EAR below this value → eyes considered closed
MAX_PITCH_DEGREES    = 30     # vertical head tilt limit before "looking away"
MAX_EVENTS           = 20     # maximum unfocus events kept in history

# ─── UI colour palette (cyberpunk dark theme) ──────────────────────────────────

BG      = "#0a0e1a"   # main background
BG2     = "#0f1526"   # card / panel background
ACCENT  = "#00ff88"   # green  — focused / positive
ACCENT2 = "#00ccff"   # cyan   — neutral data values
RED     = "#ff3366"   # red    — unfocused / alert
YELLOW  = "#ffcc00"   # yellow — grace period / warning
TEXT    = "#c8d8e8"   # primary text
DIM     = "#4a5a6a"   # labels / secondary text
BORDER  = "#1e2a3a"   # panel borders

# ─── Static auth (demo) ───────────────────────────────────────────────────────
# NOTE: This is intentionally simple/static for local demos.
# If you later need real auth, replace this with proper user management.
STATIC_USERS = {
    # username: {password, role}
    "admin":    {"password": "admin123", "role": "admin"},
    "employee": {"password": "emp123",   "role": "employee"},
}
