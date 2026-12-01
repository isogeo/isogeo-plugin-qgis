"""Helpers for performance scenarios (perf_*.py): timed actions without the harness settle
delays."""

from scenarios import common

UI_SETTLE_MS = 600  # lets pending paint/layout events run inside the timed step


def timed_search(h, label, action, timeout=60):
    """Time an action until the plugin has handled the search reply it triggers."""
    since = h.signal_counts["search"]
    with h.timed(label):
        action()
        ok = h.wait_signal("search", since, timeout)
    h.log("timed_action", label=label, completed=ok)
    h.settle(quiet_ms=800)
    return ok


def timed_ui(h, label, action):
    """Time a pure UI action (no request): the freezes measured inside are the relevant metric."""
    with h.timed(label):
        action()
        h.pump(UI_SETTLE_MS)


def open_plugin_timed(h, label):
    return timed_search(h, label, lambda: h.plugin.actions[0].trigger(), timeout=90)


def show_results(h):
    common.ensure_results_shown(h)
