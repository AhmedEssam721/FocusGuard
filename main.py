"""
main.py
=======
Entry point — wires all modules together and starts the application.

Team member responsible: _______________

This file owns the shared application state dictionary (`state`) that
connects the UI, camera thread, and focus state machine without any of
them needing to import each other directly.

Module dependency map
─────────────────────

    main.py
    ├── constants.py       (shared numbers + colours — no dependencies)
    ├── eye_tracking.py    (imports constants)
    ├── head_pose.py       (imports constants)
    ├── focus_state.py     (imports constants)
    ├── camera_thread.py   (imports constants, eye_tracking, head_pose)
    └── ui.py              (imports constants)

Run
---
    python main.py
"""

import tkinter as tk
from tkinter import messagebox

from focus_state   import FocusStateMachine
from ui            import FocusGuardUI
from constants     import STATIC_USERS
import storage


def main():
    # ── Shared mutable state ─────────────────────────────────────────────────
    # This dict is the single source of truth that UI and camera thread share.
    # The camera thread WRITES to it; the UI thread READS from it.
    state = {
        # Components (set at runtime)
        "fsm":          None,
        "cam_thread":   None,
        "monitoring":   False,

        # Per-frame data written by CameraThread, read by UI
        "face_detected": False,
        "yaw":           0.0,
        "pitch":         0.0,
        "ear":           0.0,
        "on_screen":     False,

        # Settings controlled by UI sliders (tk.DoubleVar)
        "grace_var": None,   # filled below
        "yaw_var":   None,
        "wage_var":  None,

        # Callbacks from main → UI
        "toggle_cb": None,   # filled below
        "close_cb":  None,

        # Auth / access control
        "role": None,        # "admin" | "employee"
        "username": None,
    }

    # ── Create root window FIRST so tk.DoubleVar has a master ──────────────
    # tk.DoubleVar requires a Tk root to exist before it can be instantiated.
    # We create the root window here, then pass it into FocusGuardUI.
    root = tk.Tk()

    state["grace_var"] = tk.DoubleVar(master=root, value=8.0)
    state["yaw_var"]   = tk.DoubleVar(master=root, value=25.0)
    state["wage_var"]  = tk.DoubleVar(master=root, value=15.0)

    # ── Callbacks ────────────────────────────────────────────────────────────

    window = None

    def toggle_monitoring():
        """Start or stop the camera thread and reset the state machine."""
        nonlocal window
        if not state["monitoring"]:
            # — Start —
            try:
                # Import camera module lazily so the UI can still run even if
                # OpenCV/NumPy binaries are broken on this machine.
                try:
                    from camera_thread import CameraThread  # local import by design
                except Exception as e:
                    raise RuntimeError(
                        "Camera module failed to import. This is usually a Python/NumPy/OpenCV "
                        "binary mismatch (common on Python 3.13)."
                    ) from e

                state["monitoring"] = True
                state["fsm"]        = FocusStateMachine()

                # Proxy object so CameraThread can read settings + write data
                cam_proxy = _AppProxy(state)
                thread = CameraThread(cam_proxy)
                state["cam_thread"] = thread
                thread.start()

                if window:
                    window.set_monitoring_active(True)
            except Exception as e:
                # Roll back to a safe stopped state
                try:
                    if state.get("cam_thread"):
                        state["cam_thread"].stop()
                except Exception:
                    pass
                state["cam_thread"] = None
                state["fsm"] = None
                state["monitoring"] = False
                if window:
                    window.set_monitoring_active(False)
                messagebox.showerror(
                    "Failed to start monitoring",
                    "Could not start camera monitoring.\n\n"
                    f"{type(e).__name__}: {e}\n\n"
                    f"Root cause: {type(getattr(e, '__cause__', None)).__name__ if getattr(e, '__cause__', None) else 'Unknown'}: "
                    f"{getattr(getattr(e, '__cause__', None), '__str__', lambda: 'Unknown')()}",
                )
        else:
            # — Stop —
            try:
                state["monitoring"] = False
                if state["cam_thread"]:
                    state["cam_thread"].stop()
                    state["cam_thread"] = None

                # Persist employee session summary for admin review
                try:
                    if state.get("fsm") and state.get("username"):
                        storage.append_session(
                            username=str(state["username"]),
                            role=str(state.get("role") or ""),
                            fsm=state["fsm"],
                            settings={
                                "grace_s": float(state["grace_var"].get()),
                                "yaw_threshold_deg": float(state["yaw_var"].get()),
                                "wage_per_hr": float(state["wage_var"].get()),
                            },
                        )
                except Exception:
                    # Persistence should never crash the UI
                    pass

                state["fsm"] = None
            except Exception as e:
                messagebox.showerror(
                    "Failed to stop monitoring",
                    f"Could not stop monitoring cleanly.\n\n{type(e).__name__}: {e}",
                )
            finally:
                if window:
                    window.set_monitoring_active(False)

    def on_close():
        try:
            if state["cam_thread"]:
                state["cam_thread"].stop()
        except Exception:
            pass
        root.destroy()

    state["toggle_cb"] = toggle_monitoring
    state["close_cb"]  = on_close

    # ── Simple login screen (static credentials) ─────────────────────────────
    # Admin: no camera preview (privacy), but can change settings and view stats.
    # Employee: camera preview + personal stats only.
    login = tk.Frame(root, bg="#0a0e1a", padx=20, pady=20)
    login.pack(fill="both", expand=True)

    tk.Label(
        login, text="FOCUSGUARD LOGIN",
        font=("Courier", 18, "bold"), bg="#0a0e1a", fg="#00ff88",
    ).pack(pady=(10, 18))

    form = tk.Frame(login, bg="#0a0e1a")
    form.pack()

    tk.Label(form, text="Username", font=("Courier", 10), bg="#0a0e1a", fg="#4a5a6a").grid(row=0, column=0, sticky="w", pady=(0, 4))
    user_var = tk.StringVar(master=root, value="")
    user_ent = tk.Entry(form, textvariable=user_var, font=("Courier", 11), width=24)
    user_ent.grid(row=1, column=0, pady=(0, 10))

    tk.Label(form, text="Password", font=("Courier", 10), bg="#0a0e1a", fg="#4a5a6a").grid(row=2, column=0, sticky="w", pady=(0, 4))
    pass_var = tk.StringVar(master=root, value="")
    pass_ent = tk.Entry(form, textvariable=pass_var, font=("Courier", 11), width=24, show="•")
    pass_ent.grid(row=3, column=0, pady=(0, 10))

    err_lbl = tk.Label(login, text="", font=("Courier", 10, "bold"), bg="#0a0e1a", fg="#ff3366")
    err_lbl.pack(pady=(0, 10))

    def start_main_ui(role: str, username: str):
        nonlocal window
        state["role"] = role
        state["username"] = username
        login.destroy()
        # Pass the already-created root so FocusGuardUI configures it
        # instead of creating a second Tk() instance.
        window = FocusGuardUI(state, root=root)
        root.protocol("WM_DELETE_WINDOW", on_close)

    def attempt_login(_evt=None):
        u = user_var.get().strip()
        p = pass_var.get()
        if not u or not p:
            err_lbl.config(text="Enter username and password.")
            return
        rec = STATIC_USERS.get(u)
        if not rec or rec.get("password") != p:
            err_lbl.config(text="Invalid username or password.")
            return
        err_lbl.config(text="")
        start_main_ui(rec["role"], u)

    btn = tk.Button(
        login, text="LOGIN",
        command=attempt_login,
        bg="#00ccff", fg="#0a0e1a", font=("Courier", 11, "bold"),
        relief="flat", padx=24, pady=8, cursor="hand2",
    )
    btn.pack(pady=(6, 0))

    # Convenience: Enter to submit
    user_ent.bind("<Return>", attempt_login)
    pass_ent.bind("<Return>", attempt_login)
    user_ent.focus_set()

    root.mainloop()


# ─── Proxy ───────────────────────────────────────────────────────────────────

class _AppProxy:
    """
    A lightweight proxy that CameraThread uses to read settings and write
    per-frame data back into the shared state dict.

    CameraThread was designed to call `self.app.yaw_threshold` etc., so
    this proxy satisfies that interface without coupling the thread to the UI.
    """

    def __init__(self, state: dict):
        self._state = state

    # Settings (read by camera thread each frame)
    @property
    def yaw_threshold(self): return self._state["yaw_var"].get()
    @property
    def grace_period(self):  return self._state["grace_var"].get()
    @property
    def wage(self):          return self._state["wage_var"].get()
    @property
    def fsm(self):           return self._state["fsm"]

    # Per-frame data (written by camera thread)
    @property
    def face_detected(self):          return self._state["face_detected"]
    @face_detected.setter
    def face_detected(self, v):       self._state["face_detected"] = v

    @property
    def yaw(self):                    return self._state["yaw"]
    @yaw.setter
    def yaw(self, v):                 self._state["yaw"] = v

    @property
    def pitch(self):                  return self._state["pitch"]
    @pitch.setter
    def pitch(self, v):               self._state["pitch"] = v

    @property
    def ear(self):                    return self._state["ear"]
    @ear.setter
    def ear(self, v):                 self._state["ear"] = v

    @property
    def on_screen(self):              return self._state["on_screen"]
    @on_screen.setter
    def on_screen(self, v):           self._state["on_screen"] = v


if __name__ == "__main__":
    main()