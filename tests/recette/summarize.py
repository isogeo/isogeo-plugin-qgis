"""Aggregate run summaries into a markdown table (scenario x plugin version, failed checks listed).

Run: python tests/recette/summarize.py [--since 20261130-130000]
"""

import argparse
import json
from pathlib import Path

RUNS = Path(__file__).resolve().parent / "_runs"


def collect(since: str):
    rows = {}
    for summary_file in sorted(RUNS.glob("*/summary.json")):
        run = summary_file.parent.name
        if run < since:
            continue
        label = run.split("_", 2)[2] if run.count("_") >= 2 else ""
        for s in json.loads(summary_file.read_text(encoding="utf-8")):
            key = (s["scenario"] + (" [" + label + "]" if label else ""))
            rows.setdefault(key, {})[s.get("plugin_version")] = s  # latest run wins
    return rows


def cell(s):
    if s is None:
        return ""
    if not s.get("report", True) or s.get("exit") == "timeout":
        return "no report / timeout"
    status = "OK" if not s["failed_checks"] and not s["harness_error"] else "FAIL"
    details = ", ".join(s["failed_checks"])
    if s["exceptions"]:
        details += " ({} exception(s))".format(s["exceptions"])
    return status + (": " + details if details.strip() else "")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", default="")
    args = parser.parse_args()
    rows = collect(args.since)
    versions = sorted({v for r in rows.values() for v in r if v}, reverse=True)
    print("| Scenario | " + " | ".join(versions) + " |")
    print("|---" * (len(versions) + 1) + "|")
    for scenario in sorted(rows):
        cells = " | ".join(cell(rows[scenario].get(v)) for v in versions)
        print("| {} | {} |".format(scenario, cells))


if __name__ == "__main__":
    main()
