"""
head_pose.py
============
Estimates the user's head rotation using facial landmark geometry —
no camera calibration required.

Team member responsible: _______________

How it works
------------
We derive two angles from the relative positions of key landmarks:

  YAW  (left/right rotation)
  ─────────────────────────
  The nose tip should sit at the horizontal midpoint between both eye corners
  when the user faces straight ahead.  If the nose drifts left/right relative
  to the eye midpoint, the user has rotated their head horizontally.

      yaw = atan2(nose_offset, eye_width) × scale_factor

  PITCH (up/down tilt)
  ────────────────────
  The mouth centre should be roughly halfway between the eye level and chin
  when neutral.  Deviation above or below that midpoint indicates head tilt.

      pitch = (mouth_y − mid_face_y) / face_height × −60

Both values are returned in degrees.
A positive yaw  → head turned right.
A positive pitch → head tilted up.

Focus decision rule (used by camera_thread.py):
  looking_away = |yaw| > yaw_threshold  OR  |pitch| > MAX_PITCH_DEGREES
"""

import math
from constants import (
    NOSE_TIP, CHIN,
    LEFT_EYE_L, RIGHT_EYE_R,
    LEFT_MOUTH, RIGHT_MOUTH,
    MAX_PITCH_DEGREES,
)


# ─── Public API ───────────────────────────────────────────────────────────────

def estimate_head_pose(landmarks, img_w: int, img_h: int) -> tuple:
    """
    Estimate head yaw and pitch from face landmarks.

    Parameters
    ----------
    landmarks : MediaPipe landmark list (face_mesh result)
    img_w     : frame width  in pixels
    img_h     : frame height in pixels

    Returns
    -------
    (yaw, pitch) — both in degrees (float, float)
    """
    def px(idx):
        """Convert one landmark to (x, y) pixel coordinates."""
        return (landmarks[idx].x * img_w, landmarks[idx].y * img_h)

    nose    = px(NOSE_TIP)
    chin    = px(CHIN)
    l_eye   = px(LEFT_EYE_L)
    r_eye   = px(RIGHT_EYE_R)
    l_mouth = px(LEFT_MOUTH)
    r_mouth = px(RIGHT_MOUTH)

    # ── Yaw ──────────────────────────────────────────────────────────────────
    eye_center_x = (l_eye[0] + r_eye[0]) / 2
    eye_width    = abs(l_eye[0] - r_eye[0])
    nose_offset  = nose[0] - eye_center_x
    # atan2 gives radians; multiply by scale factor to amplify small tilts
    yaw = math.degrees(math.atan2(nose_offset, eye_width + 1e-6)) * 1.8

    # ── Pitch ────────────────────────────────────────────────────────────────
    eye_y        = (l_eye[1] + r_eye[1]) / 2
    face_height  = abs(chin[1] - eye_y)
    mouth_center = (l_mouth[1] + r_mouth[1]) / 2
    mid_face     = (chin[1] + eye_y) / 2
    pitch        = (mouth_center - mid_face) / (face_height + 1e-6) * -60

    return yaw, pitch


def is_looking_away(yaw: float, pitch: float, yaw_threshold: float) -> bool:
    """
    Return True if the head rotation exceeds the configured limits.

    Parameters
    ----------
    yaw           : horizontal rotation in degrees
    pitch         : vertical tilt in degrees
    yaw_threshold : configurable limit (set by the user via UI slider)
    """
    return abs(yaw) > yaw_threshold or abs(pitch) > MAX_PITCH_DEGREES
