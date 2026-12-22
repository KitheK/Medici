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
        """Make up a run missed while the computer was off, without making the page wait.

        The stage checks and runs under the refresh's own lock, so this and a start-up task
        started at the same moment never both run it.
        """
        if self._stages.refresh is not None:
            self._begin(catch_up=True)

    def start(self) -> None:
        self._begin(catch_up=False)

    def _begin(self, *, catch_up: bool) -> None:
        with self._lock:
            if self._running:
                return
            self._running = True
        threading.Thread(
            target=self._run, args=(catch_up,), name="medici-refresh", daemon=True
        ).start()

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

    def _run(self, catch_up: bool) -> None:
        report: dict[str, Any] | None = {"added": 0, "removed": 0, "failed": ["refresh"]}
        try:
            stage = self._stages.refresh
            with self._stages.connect() as conn:
                now = self._clock()
                done = stage.run_if_due(conn, now=now) if catch_up else stage.run(conn, now=now)
            report = None if done is None else {k: done[k] for k in ("added", "removed", "failed")}
        except Exception as exc:  # a failed refresh must not end the server
            _note(exc)
        finally:
            with self._lock:
                if report is not None:  # None: nothing was due, so the last report stands
                    self._report = report
                self._running = False


def _note(exc: Exception) -> None:
    # Only the type: the message could hold a name or an address.
    print(f"medici: refresh failed ({type(exc).__name__})", file=sys.stderr)
