"""Run the refresh in the background, one at a time."""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from datetime import datetime
from typing import Any

from medici.api.stages import Stages


class Refresher:
    def __init__(self, stages: Stages, clock: Callable[[], datetime]) -> None:
        self._stages = stages
        self._clock = clock
        self._lock = threading.Lock()
        self._running = False
        self._report: dict[str, Any] = {"added": 0, "removed": 0, "failed": []}

    def start_if_due(self) -> None:
        """Make up a run missed while the computer was off, without making the page wait."""
        stage = self._stages.refresh
        if stage is None:
            return
        try:
            with self._stages.connect() as conn:
                due = stage.is_due(conn, now=self._clock())
        except Exception as exc:  # the page must still open
            _note(exc)
            return
        if due:
            self.start()

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._running = True
        threading.Thread(target=self._run, name="medici-refresh", daemon=True).start()

    def state(self) -> dict[str, Any]:
        stage = self._stages.refresh
        last = None
        if stage is not None:
            with self._stages.connect() as conn:
                last = stage.last_run(conn)
        with self._lock:
            return {
                "running": self._running,
                "last_run_at": last.isoformat() if last else None,
                **self._report,
            }

    def _run(self) -> None:
        report: dict[str, Any] = {"added": 0, "removed": 0, "failed": ["refresh"]}
        try:
            with self._stages.connect() as conn:
                done = self._stages.refresh.run(conn, now=self._clock())
            report = {key: done[key] for key in ("added", "removed", "failed")}
        except Exception as exc:  # a failed refresh must not end the server
            _note(exc)
        finally:
            with self._lock:
                self._report = report
                self._running = False


def _note(exc: Exception) -> None:
    # Only the type: the message could hold a name or an address.
    print(f"medici: refresh failed ({type(exc).__name__})", file=sys.stderr)
