"""Performance: first opening of the dock (authentication, shares, first search and results), then
close / reopen cycles."""

from scenarios import common, perf_common

CYCLES = 3


def run(h):
    h.start_perf()
    perf_common.open_plugin_timed(h, "open_dock_first_time")
    for cycle in range(1, CYCLES + 1):
        perf_common.timed_ui(h, "close_dock_{}".format(cycle), lambda: common.close_dock(h))
        perf_common.open_plugin_timed(h, "reopen_dock_{}".format(cycle))
