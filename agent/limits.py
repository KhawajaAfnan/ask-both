"""Keeps a public copy from being used up. Switched on with ASKBOTH_PUBLIC=1.

Counts are kept in memory, so they are exact on a host that runs one process. A restart
clears them, and a host that starts several copies (Vercel) counts in each one, so the
real Olostep balance is checked before every paid run too. That check is the hard stop.
"""

import os
import threading
import time

DAY = 86400
# kind: (per visitor per day, everyone per day, running at once, most credits one can use)
LIMITS = {"compare": (3, 10, 2, 250), "ask": (10, 40, 3, 100)}
KEEP_CREDITS = 300
WORDS = {"compare": "new comparisons", "ask": "questions"}


class LimitError(RuntimeError):
    """The public copy has reached a limit. The message is shown to the visitor."""


class Limits:
    def __init__(self, credits=None, clock=time.time):
        self._credits, self._clock = credits, clock
        self._lock = threading.Lock()
        self._used: dict[str, list[tuple[float, str]]] = {kind: [] for kind in LIMITS}
        self._running = dict.fromkeys(LIMITS, 0)

    def start(self, kind: str, visitor: str) -> None:
        """Books one paid run, or raises LimitError. Call finish() when it ends."""
        each, everyone, at_once, cost = LIMITS[kind]
        with self._lock:
            since = self._clock() - DAY
            used = self._used[kind] = [(t, v) for t, v in self._used[kind] if t > since]
            if sum(v == visitor for _, v in used) >= each:
                raise LimitError(f"You’ve used today’s {each} {WORDS[kind]}. The examples still work, or run your own copy from GitHub.")
            if len(used) >= everyone:
                raise LimitError(f"This demo has reached today’s limit for {WORDS[kind]}. The examples still work, or run your own copy from GitHub.")
            if self._running[kind] >= at_once:
                raise LimitError("Other people are using the demo right now. Try again in a couple of minutes, or open an example.")
            used.append((self._clock(), visitor))
            self._running[kind] += 1
        try:
            enough = self._credits is None or self._credits() >= KEEP_CREDITS + cost
        except Exception:  # if the balance can't be read, don't spend
            enough = False
        if not enough:
            self.finish(kind)
            raise LimitError("This demo can’t run anything new right now. The examples still work, or run your own copy from GitHub.")

    def finish(self, kind: str) -> None:
        with self._lock:
            self._running[kind] -= 1


def is_public() -> bool:
    return os.environ.get("ASKBOTH_PUBLIC") == "1"
