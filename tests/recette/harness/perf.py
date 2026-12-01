"""Performance instruments for the harness: UI freeze detector, main-thread stack sampler, timed
steps and API timings. Results go to perf.json (next to report.json).

- FreezeDetector: a 20 ms QTimer heartbeat; a late tick means the main thread (UI) was blocked.
- StackSampler: a background thread reads the main thread's Python stack every SAMPLE_MS. Samples
  taken during a freeze tell which plugin functions were running. A freeze without samples means the
  main thread held the GIL in C++ (Qt/QGIS) code.
- Harness.timed(label): wall time of a scenario step, with the freezes that occurred meanwhile.
"""

import sys
import threading
import time
from collections import Counter
from contextlib import contextmanager

from qgis.PyQt.QtCore import QTimer

HEARTBEAT_MS = 20
FREEZE_MS = 100
SAMPLE_MS = 10
PLUGIN_MARK = "isogeo_search_engine/"
PLUGIN_PREFIX = "plugin:"
HARNESS_FRAMES = ("harness/", "scenarios/")


def _frame_label(frame):
    """'plugin:<path in plugin>:func:line' for plugin code, '<dir>/<file>:func:line' otherwise."""
    code = frame.f_code
    path = code.co_filename.replace("\\", "/")
    if PLUGIN_MARK in path:
        path = PLUGIN_PREFIX + path.split(PLUGIN_MARK, 1)[1]
    else:
        path = "/".join(path.rsplit("/", 2)[-2:])
    return "{}:{}:{}".format(path, code.co_name, frame.f_lineno)


class StackSampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.main_id = threading.main_thread().ident
        self.samples = []  # (timestamp, tuple of frame labels, innermost first)
        self.running = True

    def run(self):
        while self.running:
            frame = sys._current_frames().get(self.main_id)
            stack = []
            while frame is not None and len(stack) < 60:
                stack.append(_frame_label(frame))
                frame = frame.f_back
            self.samples.append((time.perf_counter(), tuple(stack)))
            time.sleep(SAMPLE_MS / 1000)


class FreezeDetector:
    def __init__(self):
        self.freezes = []  # (start, duration_ms)
        self.last = time.perf_counter()
        self.timer = QTimer()
        self.timer.setInterval(HEARTBEAT_MS)
        self.timer.timeout.connect(self._tick)

    def start(self):
        self.last = time.perf_counter()
        self.timer.start()

    def _tick(self):
        now = time.perf_counter()
        late_ms = (now - self.last) * 1000 - HEARTBEAT_MS
        if late_ms > FREEZE_MS:
            self.freezes.append((self.last, late_ms))
        self.last = now


def without_harness(stack):
    """Stack frames (innermost first) without the harness ones."""
    return [f for f in stack if not f.startswith(HARNESS_FRAMES)]


def hotspots(stacks):
    """For a set of samples: innermost plugin frame (responsible plugin code) and innermost frame
    (what was actually running, possibly the standard library) counts."""
    plugin, innermost = Counter(), Counter()
    for stack in stacks:
        frames = without_harness(stack)
        plugin[next((f for f in frames if f.startswith(PLUGIN_PREFIX)), "<no plugin frame>")] += 1
        innermost[frames[0] if frames else "<no Python frame>"] += 1
    total = max(len(stacks), 1)

    def shares(counter):
        return [{"frame": f, "share": round(n / total, 2)} for f, n in counter.most_common(6)]

    return shares(plugin), shares(innermost)


REQUEST_KINDS = (("/oauth/token", "token"), ("/shares", "shares"), ("/resources/search", "search"))
SIGNAL_OF_KIND = {"token": "api", "shares": "shares", "search": "search", "details": "details"}


def reply_kind(url):
    return next((kind for mark, kind in REQUEST_KINDS if mark in url), "details")


def api_timings(events):
    """Per API request: network time (send -> reply received) and plugin processing time (reply
    received -> signal handled by the plugin slots), from the harness events."""
    pending = {k: [] for k in SIGNAL_OF_KIND}
    replied = {k: [] for k in SIGNAL_OF_KIND}
    timings = []
    for e in events:
        if e["kind"] == "api_send":
            pending[e["request_type"]].append(e)
        elif e["kind"] == "api_reply":
            kind = reply_kind(e["url"])
            if pending[kind]:
                replied[kind].append((pending[kind].pop(0), e))
        elif e["kind"] == "api_signal":
            kind = next((k for k, s in SIGNAL_OF_KIND.items() if s == e["signal"]), None)
            if kind and replied[kind]:
                send, reply = replied[kind].pop(0)
                timings.append({
                    "kind": kind, "at_s": send["t"],
                    "network_ms": round((reply["t"] - send["t"]) * 1000),
                    "processing_ms": round((e["t"] - reply["t"]) * 1000),
                })
    return timings


class Perf:
    def __init__(self):
        self.detector = FreezeDetector()
        self.sampler = StackSampler()
        self.steps = []
        self.t0 = time.perf_counter()

    def start(self):
        self.detector.start()
        self.sampler.start()

    def stop(self):
        self.sampler.running = False
        self.detector.timer.stop()

    @contextmanager
    def timed(self, label):
        start = time.perf_counter()
        yield
        end = time.perf_counter()
        self.steps.append({"label": label, "start": start, "end": end})

    def _freeze_report(self, start, duration_ms):
        end = start + duration_ms / 1000
        stacks = [s for t, s in self.sampler.samples if start <= t <= end]
        plugin, innermost = hotspots(stacks)
        example = without_harness(stacks[len(stacks) // 2])[:20] if stacks else []
        return {
            "at_s": round(start - self.t0, 3), "duration_ms": round(duration_ms),
            "samples": len(stacks), "plugin_code": plugin, "running": innermost,
            "example_stack": example,
        }

    def report(self):
        freezes = [self._freeze_report(s, d) for s, d in self.detector.freezes]
        steps = []
        for step in self.steps:
            starts = [s for s, _ in self.detector.freezes]
            inside = [f for f, s in zip(freezes, starts) if step["start"] <= s <= step["end"]]
            duration = round((step["end"] - step["start"]) * 1000)
            steps.append({
                "label": step["label"], "duration_ms": duration,
                "frozen_ms": sum(f["duration_ms"] for f in inside), "freezes": len(inside),
                "worst_freeze_ms": max((f["duration_ms"] for f in inside), default=0),
            })
        return {
            "steps": steps,
            "freezes": freezes,
            "total_frozen_ms": sum(f["duration_ms"] for f in freezes),
            "samples": len(self.sampler.samples),
        }
