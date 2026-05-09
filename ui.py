"""
ui.py
=====
Builds the entire Tkinter window and refreshes all widgets every 250 ms.

Team member responsible: _______________

Layout overview
───────────────
┌──────────── Header (clock) ────────────┐
├──────────────┬─────────────────────────┤
│  Left column │  Right column           │
│              │                         │
│  Camera feed │  Session stats          │
│  640 × 480   │  Focus ring             │
│              │  Settings sliders       │
│  Gauges row  │  Unfocus events list    │
│  (YAW/PITCH  │                         │
│   EAR/STATUS)│                         │
└──────────────┴─────────────────────────┘

The UI never talks to the camera directly.
It reads data written by CameraThread into app.* attributes and
calls app.fsm.* properties for stats.
"""

import tkinter as tk
from tkinter import ttk
from datetime import datetime

import storage

from constants import (
    BG, BG2, ACCENT, ACCENT2, RED, YELLOW, TEXT, DIM, BORDER,
    EAR_CLOSED_THRESHOLD,
)


class FocusGuardUI:
    """
    Main application window.

    Inherits from tk.Tk so it IS the root window.
    All data it displays comes from:
      - self.fsm          (FocusStateMachine)
      - self.cam_thread   (CameraThread)
      - self.*            (face_detected, yaw, pitch, ear, on_screen)
    These are set by main.py before the window is created.
    """

    def __init__(self, app_state: dict, root: tk.Tk = None):
        """
        Parameters
        ----------
        app_state : dict with keys:
            fsm, cam_thread, face_detected, yaw, pitch, ear,
            on_screen, monitoring, grace_var, yaw_var, wage_var,
            toggle_cb   <- callback for Start/Stop button
            close_cb    <- callback for window close
        root : an already-created tk.Tk() instance passed in from main.py.
               Using the same root avoids creating a second Tk() window,
               which is what caused the DoubleVar crash at startup.
        """
        # Do NOT call super().__init__() -- we reuse the root that main.py
        # already created so there is exactly one Tk() instance alive.
        self._root = root
        self._s    = app_state
        self._role = (app_state.get("role") or "employee").lower()

        root.title("FocusGuard - Eye Gaze Monitor")
        root.configure(bg=BG)
        root.resizable(False, False)

        self._build_ui()
        self._ui_loop()

    # ════════════════════════════════════════════════════════════════════════
    # UI Construction
    # ════════════════════════════════════════════════════════════════════════

    def _build_ui(self):
        self._build_header()
        tk.Frame(self._root, bg=BORDER, height=1).grid(row=1, column=0, columnspan=2, sticky="ew")
        self._build_left_column()
        self._build_right_column()
        self._root.columnconfigure(0, weight=1)
        self._root.columnconfigure(1, weight=0)

    # ── Header ──────────────────────────────────────────────────────────────

    def _build_header(self):
        hdr = tk.Frame(self._root, bg=BG, padx=16, pady=10)
        hdr.grid(row=0, column=0, columnspan=2, sticky="ew")
        tk.Label(hdr, text="◈ FOCUSGUARD", font=("Courier", 18, "bold"),
                 bg=BG, fg=ACCENT).pack(side="left")
        self._clock_lbl = tk.Label(hdr, text="", font=("Courier", 11),
                                   bg=BG, fg=ACCENT2)
        self._clock_lbl.pack(side="right")

    # ── Left column (camera + gauges) ────────────────────────────────────────

    def _build_left_column(self):
        left = tk.Frame(self._root, bg=BG, padx=12, pady=12)
        left.grid(row=2, column=0, sticky="nsew")

        self._cam_canvas = None
        self._no_cam_text = None

        if self._role != "admin":
            # Camera canvas (employee view)
            self._cam_canvas = tk.Canvas(
                left, width=640, height=480, bg="#000",
                highlightthickness=1, highlightbackground=BORDER,
            )
            self._cam_canvas.pack()
            self._no_cam_text = self._cam_canvas.create_text(
                320, 240, text="[ CAMERA OFFLINE ]",
                fill=DIM, font=("Courier", 14, "bold"),
            )
        else:
            # Admin privacy: no camera preview
            privacy = tk.Frame(
                left, bg=BG2, width=640, height=480, padx=16, pady=16,
                highlightthickness=1, highlightbackground=BORDER,
            )
            privacy.pack()
            privacy.pack_propagate(False)
            tk.Label(
                privacy,
                text="CAMERA HIDDEN (ADMIN PRIVACY MODE)",
                font=("Courier", 13, "bold"),
                bg=BG2, fg=ACCENT2,
            ).pack(pady=(120, 10))
            tk.Label(
                privacy,
                text="You can control settings and view employee statistics,\n"
                     "but the live camera feed is not shown.",
                font=("Courier", 10),
                bg=BG2, fg=DIM, justify="center",
            ).pack()

        # Start / Stop button
        btn_frame = tk.Frame(left, bg=BG, pady=8)
        btn_frame.pack()
        self._start_btn = tk.Button(
            btn_frame, text="▶  START MONITORING",
            command=self._s["toggle_cb"],
            bg=ACCENT, fg=BG, font=("Courier", 11, "bold"),
            relief="flat", padx=20, pady=6, cursor="hand2",
        )
        self._start_btn.pack()

        # Gauges row
        gauges = tk.Frame(left, bg=BG)
        gauges.pack(fill="x", pady=(4, 0))
        self._yaw_gauge    = self._make_gauge(gauges, "YAW",    "0.0°")
        self._pitch_gauge  = self._make_gauge(gauges, "PITCH",  "0.0°")
        self._ear_gauge    = self._make_gauge(gauges, "EAR",    "0.00")
        self._status_gauge = self._make_gauge(gauges, "STATUS", "IDLE")

    # ── Right column (stats + settings + events) ─────────────────────────────

    def _build_right_column(self):
        right = tk.Frame(self._root, bg=BG, padx=12, pady=12, width=320)
        right.grid(row=2, column=1, sticky="nsew")
        right.grid_propagate(False)

        self._events_text = None
        self._emp_log_text = None
        self._emp_pick = None

        # Session stats
        self._section(right, "SESSION STATS")
        stats_grid = tk.Frame(right, bg=BG2, padx=10, pady=8,
                              highlightbackground=BORDER, highlightthickness=1)
        stats_grid.pack(fill="x", pady=(0, 10))
        self._focus_pct_lbl = self._stat_row(stats_grid, "Focus %",      "100.0%",  0)
        self._work_time_lbl = self._stat_row(stats_grid, "Work Time",    "00:00:00", 1)
        self._unfocus_lbl   = self._stat_row(stats_grid, "Unfocus Time", "00:00:00", 2)
        self._incidents_lbl = self._stat_row(stats_grid, "Incidents",    "0",        3)
        self._deduction_lbl = self._stat_row(stats_grid, "Deduction",    "$0.00",    4)

        # Focus ring
        ring_frame = tk.Frame(right, bg=BG)
        ring_frame.pack(pady=(0, 10))
        self._ring_canvas = tk.Canvas(ring_frame, width=120, height=120,
                                      bg=BG, highlightthickness=0)
        self._ring_canvas.pack()
        self._draw_ring(100.0)

        if self._role == "admin":
            # Settings sliders (admin only)
            self._section(right, "SETTINGS")
            sframe = tk.Frame(right, bg=BG2, padx=10, pady=8,
                              highlightbackground=BORDER, highlightthickness=1)
            sframe.pack(fill="x", pady=(0, 10))
            self._make_slider(sframe, "Grace Period (s)",   self._s["grace_var"], 3,  30,  0)
            self._make_slider(sframe, "Gaze Threshold (°)", self._s["yaw_var"],   10, 40,  1)
            self._make_slider(sframe, "Wage ($/hr)",        self._s["wage_var"],  1,  100, 2)

            # Admin tabs: session events + employee logs
            nb = ttk.Notebook(right)
            nb.pack(fill="both", expand=True)

            # Tab 1: Unfocus events (current session)
            t1 = tk.Frame(nb, bg=BG2)
            nb.add(t1, text="Session Events")
            ev_frame = tk.Frame(t1, bg=BG2, highlightbackground=BORDER, highlightthickness=1)
            ev_frame.pack(fill="both", expand=True, padx=0, pady=0)
            self._events_text = tk.Text(
                ev_frame, bg=BG2, fg=TEXT, font=("Courier", 9),
                relief="flat", state="disabled", height=10, wrap="none",
            )
            sb1 = tk.Scrollbar(ev_frame, command=self._events_text.yview)
            self._events_text.configure(yscrollcommand=sb1.set)
            self._events_text.pack(side="left", fill="both", expand=True, padx=4, pady=4)
            sb1.pack(side="right", fill="y")

            # Tab 2: Employee logs (saved history)
            t2 = tk.Frame(nb, bg=BG)
            nb.add(t2, text="Employee Logs")

            top = tk.Frame(t2, bg=BG, padx=6, pady=6)
            top.pack(fill="x")
            tk.Label(top, text="Employee:", font=("Courier", 9), bg=BG, fg=DIM).pack(side="left")

            self._emp_pick = tk.StringVar(value="")
            emp_box = ttk.Combobox(top, textvariable=self._emp_pick, state="readonly", width=16)
            emp_box.pack(side="left", padx=(6, 6))

            def refresh_employee_list():
                employees = storage.list_employees()
                emp_box["values"] = employees
                if employees and (self._emp_pick.get() not in employees):
                    self._emp_pick.set(employees[0])

            def refresh_emp_logs(*_a):
                refresh_employee_list()
                u = (self._emp_pick.get() or "").strip()
                if not u:
                    text = "No employees yet."
                else:
                    sessions = storage.load_sessions(u, limit=25)
                    text = storage.format_sessions(sessions)
                self._emp_log_text.config(state="normal")
                self._emp_log_text.delete("1.0", "end")
                self._emp_log_text.insert("end", text)
                self._emp_log_text.config(state="disabled")

            tk.Button(
                top, text="Refresh", command=refresh_emp_logs,
                bg=ACCENT2, fg=BG, font=("Courier", 9, "bold"),
                relief="flat", padx=10, pady=2, cursor="hand2",
            ).pack(side="right")

            log_frame = tk.Frame(t2, bg=BG2, highlightbackground=BORDER, highlightthickness=1)
            log_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
            self._emp_log_text = tk.Text(
                log_frame, bg=BG2, fg=TEXT, font=("Courier", 9),
                relief="flat", state="disabled", height=10, wrap="word",
            )
            sb2 = tk.Scrollbar(log_frame, command=self._emp_log_text.yview)
            self._emp_log_text.configure(yscrollcommand=sb2.set)
            self._emp_log_text.pack(side="left", fill="both", expand=True, padx=4, pady=4)
            sb2.pack(side="right", fill="y")

            emp_box.bind("<<ComboboxSelected>>", refresh_emp_logs)
            refresh_emp_logs()

    # ════════════════════════════════════════════════════════════════════════
    # Widget helpers
    # ════════════════════════════════════════════════════════════════════════

    def _make_gauge(self, parent, label, initial):
        f = tk.Frame(parent, bg=BG2, padx=8, pady=6,
                     highlightbackground=BORDER, highlightthickness=1)
        f.pack(side="left", expand=True, fill="x", padx=3)
        tk.Label(f, text=label, font=("Courier", 8), bg=BG2, fg=DIM).pack()
        val = tk.Label(f, text=initial, font=("Courier", 11, "bold"), bg=BG2, fg=ACCENT2)
        val.pack()
        return val

    def _section(self, parent, title):
        tk.Label(parent, text=f"── {title} ──", font=("Courier", 9, "bold"),
                 bg=BG, fg=DIM).pack(anchor="w", pady=(4, 2))

    def _stat_row(self, parent, label, initial, row):
        tk.Label(parent, text=label + ":", font=("Courier", 9),
                 bg=BG2, fg=DIM).grid(row=row, column=0, sticky="w", pady=1)
        val = tk.Label(parent, text=initial, font=("Courier", 10, "bold"),
                       bg=BG2, fg=TEXT)
        val.grid(row=row, column=1, sticky="e", padx=(10, 0))
        parent.columnconfigure(1, weight=1)
        return val

    def _make_slider(self, parent, label, var, from_, to, row):
        tk.Label(parent, text=label, font=("Courier", 8), bg=BG2, fg=DIM
                 ).grid(row=row * 2, column=0, columnspan=2, sticky="w")
        val_lbl = tk.Label(parent, text=f"{var.get():.0f}",
                           font=("Courier", 9, "bold"), bg=BG2, fg=ACCENT2, width=4)
        val_lbl.grid(row=row * 2, column=2, sticky="e")

        def on_change(v):
            val_lbl.config(text=f"{float(v):.0f}")

        ttk.Scale(parent, from_=from_, to=to, orient="horizontal",
                  variable=var, command=on_change
                  ).grid(row=row * 2 + 1, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        parent.columnconfigure(1, weight=1)

    # ════════════════════════════════════════════════════════════════════════
    # Focus ring
    # ════════════════════════════════════════════════════════════════════════

    def _draw_ring(self, pct: float):
        """Draw the circular focus-percentage arc on the ring canvas."""
        c = self._ring_canvas
        c.delete("all")
        cx, cy, r = 60, 60, 48
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=BG2, width=10)
        color = ACCENT if pct >= 80 else (YELLOW if pct >= 50 else RED)
        c.create_arc(cx - r, cy - r, cx + r, cy + r,
                     start=90, extent=-(pct / 100 * 359.9),
                     outline=color, width=10, style="arc")
        c.create_text(cx, cy, text=f"{pct:.0f}%",
                      font=("Courier", 14, "bold"), fill=color)

    # ════════════════════════════════════════════════════════════════════════
    # Public methods called by main.py
    # ════════════════════════════════════════════════════════════════════════

    def set_monitoring_active(self, active: bool):
        """Switch the Start/Stop button appearance."""
        if active:
            self._start_btn.config(text="◼  STOP MONITORING", bg=RED, fg="white")
        else:
            self._start_btn.config(text="▶  START MONITORING", bg=ACCENT, fg=BG)
            if self._cam_canvas and self._no_cam_text is not None:
                self._cam_canvas.delete("img")
                self._cam_canvas.itemconfigure(self._no_cam_text, state="normal")

    # ════════════════════════════════════════════════════════════════════════
    # UI refresh loop (runs every 250 ms on the main thread)
    # ════════════════════════════════════════════════════════════════════════

    def _ui_loop(self):
        self._clock_lbl.config(text=datetime.now().strftime("%H:%M:%S  %Y-%m-%d"))

        s = self._s
        if s.get("monitoring") and s.get("cam_thread"):
            try:
                if self._cam_canvas is not None:
                    self._refresh_camera(s)
                self._refresh_gauges(s)
                self._refresh_stats(s)
                if self._events_text is not None:
                    self._refresh_events(s)
            except Exception:
                # Fail safe: stop monitoring to prevent repeated crashes
                try:
                    if callable(s.get("toggle_cb")) and s.get("monitoring"):
                        s["toggle_cb"]()
                except Exception:
                    pass

        self._root.after(250, self._ui_loop)

    def _refresh_camera(self, s):
        """Update the camera canvas with the latest annotated frame."""
        try:
            import PIL.Image, PIL.ImageTk
        except Exception:
            # Pillow missing or broken: show message instead of crashing
            self._cam_canvas.delete("img")
            if self._no_cam_text is not None:
                self._cam_canvas.itemconfigure(self._no_cam_text, text="[ Pillow not installed ]", state="normal")
            return
        cam = s["cam_thread"]
        with cam.lock:
            frame = cam.frame
        if frame is None:
            return
        try:
            img   = PIL.Image.fromarray(frame).resize((640, 480))
            photo = PIL.ImageTk.PhotoImage(img)
            self._cam_canvas.delete("img")
            self._cam_canvas.create_image(0, 0, anchor="nw", image=photo, tags="img")
            self._cam_canvas._photo = photo   # prevent garbage collection
            if self._no_cam_text is not None:
                self._cam_canvas.itemconfigure(self._no_cam_text, state="hidden")
        except Exception:
            # Bad frame / conversion issue
            self._cam_canvas.delete("img")
            if self._no_cam_text is not None:
                self._cam_canvas.itemconfigure(self._no_cam_text, text="[ CAMERA ERROR ]", state="normal")

    def _refresh_gauges(self, s):
        """Update the four small data gauges under the camera."""
        yaw   = s.get("yaw", 0.0)
        pitch = s.get("pitch", 0.0)
        ear   = s.get("ear", 0.0)
        fsm   = s.get("fsm")
        if not fsm:
            return

        yaw_c = RED if abs(yaw) > s["yaw_var"].get() else ACCENT2
        self._yaw_gauge.config(text=f"{yaw:+.1f}°", fg=yaw_c)

        pit_c = RED if abs(pitch) > 30 else ACCENT2
        self._pitch_gauge.config(text=f"{pitch:+.1f}°", fg=pit_c)

        ear_c = RED if ear < EAR_CLOSED_THRESHOLD and s.get("face_detected") else ACCENT2
        self._ear_gauge.config(text=f"{ear:.2f}", fg=ear_c)

        self._status_gauge.config(text=fsm.state_label, fg=fsm.state_color)

    def _refresh_stats(self, s):
        """Update the session stats panel and focus ring."""
        fsm = s.get("fsm")
        if not fsm:
            return
        pct = fsm.focus_pct

        self._focus_pct_lbl.config(
            text=f"{pct:.1f}%",
            fg=ACCENT if pct >= 80 else (YELLOW if pct >= 50 else RED),
        )
        self._work_time_lbl.config(text=_fmt(fsm.focus_time + fsm.unfocus_time))
        self._unfocus_lbl.config(text=_fmt(fsm.unfocus_time))
        self._incidents_lbl.config(text=str(len(fsm.events)))
        self._deduction_lbl.config(
            text=f"${fsm.total_deduction:.2f}",
            fg=RED if fsm.total_deduction > 0 else TEXT,
        )
        self._draw_ring(pct)

    def _refresh_events(self, s):
        """Rewrite the unfocus events log."""
        fsm = s.get("fsm")
        if not fsm:
            return
        self._events_text.config(state="normal")
        self._events_text.delete("1.0", "end")
        for ev in fsm.events:
            self._events_text.insert(
                "end",
                f"[{ev['time']}]  {ev['duration']:.0f}s  -${ev['deduction']:.2f}\n",
            )
        self._events_text.config(state="disabled")


# ─── Utility ─────────────────────────────────────────────────────────────────

def _fmt(seconds: float) -> str:
    """Convert a seconds float to HH:MM:SS string."""
    s = int(seconds)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"