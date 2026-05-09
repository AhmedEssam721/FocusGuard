"""
focus_state.py
==============
Implements the focus state machine and wage deduction calculator.

Team member responsible: _______________

State machine diagram
─────────────────────

                   gaze leaves screen
    ┌─────────┐  ─────────────────────►  ┌─────────────┐
    │ FOCUSED │                           │ GRACE PERIOD│
    └─────────┘  ◄─────────────────────  └─────────────┘
         ▲           gaze returns                │
         │                                       │ grace expires
         │       gaze returns                    ▼
         │      ◄────────────────────   ┌──────────────┐
         └───────────────────────────── │  UNFOCUSED   │
                                        └──────────────┘

Rules
-----
- FOCUSED     → GRACE PERIOD  : when on_screen becomes False
- GRACE PERIOD → FOCUSED      : when on_screen becomes True again (no event logged)
- GRACE PERIOD → UNFOCUSED    : when grace_sec elapses without gaze returning
- UNFOCUSED   → FOCUSED       : when gaze returns → logs an unfocus event + deduction

Deduction formula
-----------------
  deduction = (unfocus_duration_in_minutes / 60) × hourly_wage × 0.5

The 0.5 factor applies a 50 % penalty rate (configurable if needed).
"""

import time
from datetime import datetime
from collections import deque

from constants import MAX_EVENTS, ACCENT, YELLOW, RED


class FocusStateMachine:
    """
    Tracks focus state, session timers, and deduction totals.

    Usage
    -----
    fsm = FocusStateMachine()

    # Called once per camera frame (by camera_thread.py):
    fsm.tick(on_screen=True, grace_sec=8.0, wage=15.0)

    # Read stats from the UI refresh loop (ui.py):
    print(fsm.focus_pct, fsm.state_label, fsm.total_deduction)
    """

    # State constants
    FOCUSED   = "FOCUSED"
    GRACE     = "GRACE"
    UNFOCUSED = "UNFOCUSED"

    def __init__(self):
        self.state           = self.FOCUSED
        self.grace_start     = None      # timestamp when grace period began
        self.unfocus_start   = None      # timestamp when unfocus event began

        # History — most recent event first, capped at MAX_EVENTS
        self.events: deque = deque(maxlen=MAX_EVENTS)

        # Running totals
        self.total_deduction = 0.0       # cumulative $ deducted this session
        self.focus_time      = 0.0       # seconds spent focused (+ grace)
        self.unfocus_time    = 0.0       # seconds spent unfocused

        self.session_start   = time.time()
        self._last_tick      = time.time()

    # ── Core update ──────────────────────────────────────────────────────────

    def tick(self, on_screen: bool, grace_sec: float, wage: float) -> None:
        """
        Advance the state machine by one frame.

        Parameters
        ----------
        on_screen : True if the user is currently looking at the screen
        grace_sec : grace period duration in seconds (from UI slider)
        wage      : hourly wage in $ (from UI slider)
        """
        now = time.time()
        dt  = now - self._last_tick
        self._last_tick = now

        if self.state == self.FOCUSED:
            self.focus_time += dt
            if not on_screen:
                # Start the grace period buffer
                self.state       = self.GRACE
                self.grace_start = now

        elif self.state == self.GRACE:
            # Still count grace time as "focused" (brief glances are fine)
            self.focus_time += dt
            if on_screen:
                self.state = self.FOCUSED                    # returned in time
            elif now - self.grace_start >= grace_sec:
                self.state         = self.UNFOCUSED          # grace expired
                self.unfocus_start = now

        elif self.state == self.UNFOCUSED:
            self.unfocus_time += dt
            if on_screen:
                self._record_event(now, wage)
                self.state = self.FOCUSED

    # ── Internal ─────────────────────────────────────────────────────────────

    def _record_event(self, now: float, wage: float) -> None:
        """Log one unfocus event and calculate its deduction."""
        duration   = now - self.unfocus_start
        deduction  = (duration / 3600) * wage * 0.5
        self.total_deduction += deduction
        self.events.appendleft({
            "time":      datetime.now().strftime("%H:%M:%S"),
            "duration":  duration,    # seconds (float)
            "deduction": deduction,   # dollars (float)
        })

    # ── Read-only properties (used by ui.py) ──────────────────────────────────

    @property
    def focus_pct(self) -> float:
        """Percentage of session time spent focused (0–100)."""
        total = self.focus_time + self.unfocus_time
        return (self.focus_time / total * 100) if total > 0 else 100.0

    @property
    def state_label(self) -> str:
        """Human-readable state name for the UI status gauge."""
        return {
            self.FOCUSED:   "FOCUSED",
            self.GRACE:     "GRACE PERIOD",
            self.UNFOCUSED: "UNFOCUSED",
        }[self.state]

    @property
    def state_color(self) -> str:
        """UI colour matching the current state."""
        return {
            self.FOCUSED:   ACCENT,
            self.GRACE:     YELLOW,
            self.UNFOCUSED: RED,
        }[self.state]
