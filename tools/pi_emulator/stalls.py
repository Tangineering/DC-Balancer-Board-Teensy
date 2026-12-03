"""Process-stall record of one emulator run: stalls.csv (WQ-081 Emulator Node
Clock).

The fw39-bench SDP step showed a whole-process stall (send gaps 86.5 ms then
219.8 ms, a 307 ms telemetry receive gap, every bag topic silent 211.7 ms),
80 ms short of the 300 ms bridge-silent SAFE, and the run folder held nothing
that attributed it.  This module records, for every run:

  * a GAP row for each loop or timer that resumed late:
      sender                 the 50 Hz sender thread, gap between passes
      main-rx                the main loop (telemetry receive, USB, safety),
                             gap between passes
      bridge-rx              the Pi bridge's receive thread (live runs): the
                             time from one recvfrom() return to the next call
      <node>/timer<i>        each node timer (live runs): the time the timer
                             fired after its due interval (interval - period)
    A row is written when that gap is longer than GAP_MIN_S (30 ms).
  * a GC row for each Python garbage collection (gc.callbacks) that took
    GC_LOG_MIN_S (1 ms) or longer, and for every generation-2 collection;
    the sidecar has the count, total and longest of every generation.

Columns: perf_s (time.perf_counter() at the end of the gap or collection),
run_t_s (from the first frame; empty before it), source, kind ("gap" or
"gc"), length_ms, interval_ms (the measured interval; the collection time for
gc), expected_ms (the timer period, 0 for a loop), thread, detail.

Recording takes no lock (a GC callback can run inside any thread, also one
that holds a lock): each source is ticked by one thread, and the rows go
through a deque.  The file is written by the main thread only (flush()).

Stdlib only; Python 3.8 compatible.
"""

import collections
import csv
import gc
import io
import os
import threading
import time

GAP_MIN_S = 0.030          # the item's threshold: every gap over 30 ms
GC_LOG_MIN_S = 0.001       # a collection this long or longer gets a row
HEADER = ["perf_s", "run_t_s", "source", "kind", "length_ms", "interval_ms",
          "expected_ms", "thread", "detail"]
FILE_NAME = "stalls.csv"

class StallRecorder(object):
    """Per-source gap tracking and GC timing for one run folder."""

    def __init__(self, folder_path, clock=time.perf_counter, gap_min_s=GAP_MIN_S,
                 gc_log_min_s=GC_LOG_MIN_S):
        self.path = os.path.join(folder_path, FILE_NAME)
        self.clock = clock
        self.gap_min_s = float(gap_min_s)
        self.gc_log_min_s = float(gc_log_min_s)
        self.t0 = None
        self._rows = collections.deque()
        self._last = {}                     # source -> perf time of the last tick
        self._ticks = collections.Counter()
        self._gaps = collections.Counter()
        self._max_gap = {}
        self._gc_start = {}                 # thread ident -> perf time
        self._gc = {}                       # generation -> [count, total_s, max_s]
        self._gc_installed = False
        self._fh = None                     # opened by start() or the first flush()
        self._csv = None
        self._last_flush = 0.0
        self.write_error = None
        self.closed = False

    def _open(self):
        if self._fh is None and not self.closed:
            self._fh = io.open(self.path, "w", newline="", encoding="ascii", errors="replace")
            self._csv = csv.writer(self._fh)
            self._csv.writerow(HEADER)
            self._fh.flush()

    # -- life cycle ---------------------------------------------------------------
    def start(self, t0):
        """Begin recording; `t0` is the run's first-frame perf time."""
        self.t0 = t0
        try:
            self._open()
        except (OSError, ValueError) as exc:
            self.write_error = repr(exc)
        if not self._gc_installed:
            gc.callbacks.append(self._on_gc)
            self._gc_installed = True

    def stop(self):
        """Stop recording (the rows already taken stay; flush() writes them)."""
        if self._gc_installed:
            try:
                gc.callbacks.remove(self._on_gc)
            except ValueError:
                pass
            self._gc_installed = False

    def seed(self, source, now):
        """Start the interval of `source` at `now` without counting a tick
        (a timer's creation: its first call is one period later)."""
        self._last[source] = now

    def forget(self, source):
        """The next tick of `source` starts a new interval (a loop that paused
        on purpose, e.g. a node that was stopped)."""
        self._last.pop(source, None)

    # -- recording (any thread, no lock) ---------------------------------------------
    def tick(self, source, expected_s=0.0, now=None):
        """One pass of a loop (expected_s 0) or one firing of a periodic timer
        (expected_s = its period).  Records a gap row when the interval less
        expected_s is longer than gap_min_s."""
        now = self.clock() if now is None else now
        last = self._last.get(source)
        self._last[source] = now
        self._ticks[source] += 1
        if last is None:
            return None
        interval = now - last
        late = interval - expected_s
        if late > self._max_gap.get(source, 0.0):
            self._max_gap[source] = late
        if late > self.gap_min_s:
            self._gaps[source] += 1
            self._rows.append((now, source, "gap", late, interval, expected_s,
                               threading.current_thread().name, ""))
            return late
        return None

    def _on_gc(self, phase, info):
        try:
            key = threading.get_ident()
            now = self.clock()
            if phase == "start":
                self._gc_start[key] = now
                return
            start = self._gc_start.pop(key, None)
            if start is None:
                return
            dur = now - start
            gen = int(info.get("generation", -1))
            s = self._gc.get(gen)
            if s is None:
                s = self._gc[gen] = [0, 0.0, 0.0]
            s[0] += 1
            s[1] += dur
            if dur > s[2]:
                s[2] = dur
            if dur >= self.gc_log_min_s or gen == 2:
                self._rows.append((now, "gc", "gc", dur, dur, 0.0,
                                   threading.current_thread().name,
                                   "generation %d collected %d uncollectable %d"
                                   % (gen, int(info.get("collected", 0)),
                                      int(info.get("uncollectable", 0)))))
        except Exception:               # a GC callback must never raise
            pass

    # -- the file (main thread) ----------------------------------------------------------
    def maybe_flush(self, now):
        if now - self._last_flush >= 1.0:
            self._last_flush = now
            self.flush()

    def flush(self):
        if self.closed:
            return
        try:
            self._open()
            while True:
                try:
                    p, src, kind, length, interval, expected, th, detail = self._rows.popleft()
                except IndexError:
                    break
                rt = "" if self.t0 is None or p < self.t0 else "%.6f" % (p - self.t0)
                self._csv.writerow(["%.6f" % p, rt, src, kind, "%.3f" % (1000.0 * length),
                                    "%.3f" % (1000.0 * interval), "%.3f" % (1000.0 * expected),
                                    th, detail])
            self._fh.flush()
        except (OSError, ValueError) as exc:     # observability only: never stop a run
            self.write_error = repr(exc)

    def close(self):
        self.stop()
        self.flush()
        self.closed = True
        if self._fh is not None:
            try:
                self._fh.close()
            except (OSError, ValueError):
                pass

    def summary(self):
        """The sidecar block: per source ticks, gap rows and the longest gap;
        per GC generation count, total and longest time."""
        src = {}
        for s, n in sorted(list(self._ticks.items())):
            src[s] = {"ticks": n, "gaps_over_min": self._gaps.get(s, 0),
                      "max_gap_ms": round(1000.0 * self._max_gap.get(s, 0.0), 3)}
        gcs = {}
        for g, st in sorted(list(self._gc.items())):
            n, tot, mx = list(st)
            gcs[str(g)] = {"count": n, "total_ms": round(1000.0 * tot, 3),
                           "max_ms": round(1000.0 * mx, 3)}
        return {"file": FILE_NAME, "gap_min_ms": 1000.0 * self.gap_min_s,
                "gc_log_min_ms": 1000.0 * self.gc_log_min_s, "sources": src, "gc": gcs,
                "write_error": self.write_error}
