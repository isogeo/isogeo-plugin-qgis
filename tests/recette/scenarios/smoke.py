"""Open the plugin on a fresh profile and check the first search fills the dock."""


def run(h):
    h.shot("qgis_started")
    since = h.signal_counts["search"]
    h.plugin.actions[0].trigger()  # toolbar icon
    h.check("first_search_received", h.wait_signal("search", since, timeout=90))
    h.settle()
    st = h.state("after_open")
    h.shot("dock_after_open", h.form)
    h.shot("main_window_after_open")

    form = st["form"]
    h.check("tab_search_enabled", form["tab_search_enabled"])
    h.check("type_filter_filled", form["combos"]["cbb_type"]["count"] > 1)
    h.check("no_python_exception", not any(e["kind"] == "exception" for e in h.events))
