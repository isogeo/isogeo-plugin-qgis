"""Summarize the perf.json files of one or more runs: steps (duration, frozen time) and plugin
functions ranked by cumulated UI freeze time (each freeze split according to its stack samples).

Run: python tests/recette/perf_summary.py <run_dir> [<run_dir> ...]
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path


def function_of(frame):
    """'plugin:modules/tools.py:check_proxy_configuration:409' ->
    'modules/tools.py:check_proxy_...'"""
    return re.sub(r":\d+$", "", frame.replace("plugin:", ""))


def summarize(run_dir: Path):
    blame_plugin, blame_running = defaultdict(float), defaultdict(float)
    print("\n# {}".format(run_dir.name))
    for perf_file in sorted(run_dir.glob("*/perf.json")):
        perf = json.loads(perf_file.read_text(encoding="utf-8"))
        print("\n## {} (frozen {} ms)".format(perf_file.parent.name, perf["total_frozen_ms"]))
        print("| step | duration ms | frozen ms | worst freeze ms |")
        print("| --- | --- | --- | --- |")
        for s in perf["steps"]:
            print("| {label} | {duration_ms} | {frozen_ms} | {worst_freeze_ms} |".format(**s))
        api = defaultdict(list)
        for a in perf["api"]:
            api[a["kind"]].append(a)
        for kind, items in api.items():
            net = sorted(a["network_ms"] for a in items)
            proc = sorted(a["processing_ms"] for a in items)
            msg = "- API {}: {} requests, network median {} ms, processing median {} ms (max {})"
            print(msg.format(kind, len(items), net[len(net) // 2], proc[len(proc) // 2], proc[-1]))
        for f in perf["freezes"]:
            for entry in f["plugin_code"]:
                blame_plugin[function_of(entry["frame"])] += f["duration_ms"] * entry["share"]
            for entry in f["running"]:
                blame_running[function_of(entry["frame"])] += f["duration_ms"] * entry["share"]
    for title, blame in (("plugin code", blame_plugin), ("actually running", blame_running)):
        print("\n## Cumulated freeze time by {}".format(title))
        for func, ms in sorted(blame.items(), key=lambda kv: -kv[1])[:15]:
            print("- {:>6.0f} ms  {}".format(ms, func))


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        summarize(Path(arg))
