"""
storage.py
==========
Simple local persistence for FocusGuard.

Stores each monitoring session summary as JSON Lines so Admin can review
employees' history without a database.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional


_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
_LOG_PATH = os.path.join(_DATA_DIR, "employee_sessions.jsonl")


def _ensure_paths() -> None:
    os.makedirs(_DATA_DIR, exist_ok=True)


def append_session(*, username: str, role: str, fsm: Any, settings: Dict[str, Any]) -> None:
    """
    Append one monitoring session to the JSONL log.

    `fsm` is expected to look like FocusStateMachine (focus_time, unfocus_time,
    focus_pct, total_deduction, events).
    """
    _ensure_paths()

    now = time.time()
    rec = {
        "ts": now,
        "iso": datetime.now().isoformat(timespec="seconds"),
        "username": username,
        "role": role,
        "settings": settings,
        "stats": {
            "focus_pct": float(getattr(fsm, "focus_pct", 0.0)),
            "focus_time_s": float(getattr(fsm, "focus_time", 0.0)),
            "unfocus_time_s": float(getattr(fsm, "unfocus_time", 0.0)),
            "incidents": int(len(getattr(fsm, "events", []) or [])),
            "deduction": float(getattr(fsm, "total_deduction", 0.0)),
        },
        "events": list(getattr(fsm, "events", []) or []),
    }

    with open(_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def list_employees() -> List[str]:
    """Return sorted usernames that have at least one saved session."""
    if not os.path.exists(_LOG_PATH):
        return []
    users = set()
    with open(_LOG_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            u = rec.get("username")
            if isinstance(u, str) and u:
                users.add(u)
    return sorted(users)


def load_sessions(username: str, *, limit: int = 50) -> List[Dict[str, Any]]:
    """Load most recent sessions for `username` (newest first)."""
    if not os.path.exists(_LOG_PATH):
        return []

    out: List[Dict[str, Any]] = []
    with open(_LOG_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("username") == username:
                out.append(rec)

    out.sort(key=lambda r: r.get("ts", 0), reverse=True)
    return out[: max(1, int(limit))]


def format_sessions(sessions: List[Dict[str, Any]]) -> str:
    """Format sessions into a readable multiline text block for Tkinter."""
    if not sessions:
        return "No saved sessions yet."

    lines: List[str] = []
    for s in sessions:
        stats = s.get("stats") or {}
        settings = s.get("settings") or {}
        lines.append(
            f"[{s.get('iso','')}]  Focus {stats.get('focus_pct', 0):.1f}%  "
            f"Work {int(stats.get('focus_time_s', 0))}s  Unfocus {int(stats.get('unfocus_time_s', 0))}s  "
            f"Incidents {stats.get('incidents', 0)}  Deduction ${stats.get('deduction', 0):.2f}"
        )
        lines.append(
            f"  Settings: grace={settings.get('grace_s')}s  yaw={settings.get('yaw_threshold_deg')}°  wage=${settings.get('wage_per_hr')}/hr"
        )
        evs = s.get("events") or []
        if evs:
            lines.append("  Events:")
            for ev in evs[:20]:
                lines.append(
                    f"    - [{ev.get('time','')}] {float(ev.get('duration', 0)):.0f}s  -${float(ev.get('deduction', 0)):.2f}"
                )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"

