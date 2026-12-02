"""C3: closing then reopening the dock must give a filled, usable dock.

Case "plain": reopen right after the startup search. Case "after_text_search" (control): a text
search is done before closing, so the last request URL differs from the _default one.
"""

from scenarios import common


def reopen(h, label):
    h.check(label + "_dock_closed", common.close_dock(h))
    h.state(label + "_after_close")
    since = h.signal_counts["search"]
    h.plugin.actions[0].trigger()
    got = h.wait_signal("search", since, 45)
    h.settle()
    st = h.state(label + "_after_reopen")
    h.shot(label + "_after_reopen", h.form)
    h.check(label + "_search_received", got)
    filled = common.filters_filled(st)
    h.check(label + "_filters_filled", filled, cbb_type=common.combo(st, "cbb_type"))
    h.check(label + "_tab_search_enabled", bool(st["form"] and st["form"]["tab_search_enabled"]))


def run(h):
    common.open_plugin(h)
    h.state("after_open")
    reopen(h, "plain")

    h.form.txt_input.setText("commune")
    common.search_and_wait(h, lambda: h.click(h.form.btn_search_go))
    reopen(h, "after_text_search")
