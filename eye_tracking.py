"""
eye_tracking.py
===============
Detects whether the user's eyes are open or closed using the
Eye Aspect Ratio (EAR) algorithm.

Team member responsible: _______________

How it works
------------
For each eye, six landmark points form a polygon:

        p2 --- p3
       /         \\
    p1             p4
       \\         /
        p6 --- p5

EAR = (‖p2−p6‖ + ‖p3−p5‖) / (2 × ‖p1−p4‖)

- When the eye is fully open  → EAR ≈ 0.25–0.35
- When the eye is fully closed → EAR ≈ 0.0

If the average EAR of both eyes drops below EAR_CLOSED_THRESHOLD (0.18),
the eyes are considered closed and the user is "not on screen".

Reference: Soukupová & Čech, 2016 — "Real-Time Eye Blink Detection Using
Facial Landmarks"
"""

import math
from constants import LEFT_EAR_PTS, RIGHT_EAR_PTS, EAR_CLOSED_THRESHOLD


# ─── Internal helper ─────────────────────────────────────────────────────────

def _dist(a: tuple, b: tuple) -> float:
    """Euclidean distance between two (x, y) pixel points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ─── Public API ───────────────────────────────────────────────────────────────

def eye_aspect_ratio(landmarks, indices: list, img_w: int, img_h: int) -> float:
    """
    Calculate the Eye Aspect Ratio (EAR) for one eye.

    Parameters
    ----------
    landmarks : MediaPipe landmark list (face_mesh result)
    indices   : list of 6 landmark indices for this eye
    img_w     : frame width  in pixels (to convert normalised coords)
    img_h     : frame height in pixels

    Returns
    -------
    float — EAR value (higher = more open)
    """
    # Convert normalised [0,1] coords → pixel coords
    pts = [
        (int(landmarks[i].x * img_w), int(landmarks[i].y * img_h))
        for i in indices
    ]

    # Vertical distances (eye height at two positions)
    vertical1 = _dist(pts[1], pts[5])
    vertical2 = _dist(pts[2], pts[4])

    # Horizontal distance (eye width)
    horizontal = _dist(pts[0], pts[3])

    # 1e-6 guard against division by zero
    return (vertical1 + vertical2) / (2.0 * horizontal + 1e-6)


def get_average_ear(landmarks, img_w: int, img_h: int) -> float:
    """
    Average EAR across both eyes.

    Returns a single float representing overall eye openness.
    """
    ear_left  = eye_aspect_ratio(landmarks, LEFT_EAR_PTS,  img_w, img_h)
    ear_right = eye_aspect_ratio(landmarks, RIGHT_EAR_PTS, img_w, img_h)
    return (ear_left + ear_right) / 2.0


def eyes_are_closed(landmarks, img_w: int, img_h: int) -> bool:
    """
    Return True if both eyes appear closed (EAR below threshold).

    This is the main function other modules should call.
    """
    return get_average_ear(landmarks, img_w, img_h) < EAR_CLOSED_THRESHOLD
