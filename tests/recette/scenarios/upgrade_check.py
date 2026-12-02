"""Upgrade 2/2 (run on 4.0.0 after upgrade_setup on 3.7.1, same profile): the plugin starts cleanly,
quicksearches saved by 3.7.1 are still available and apply correctly."""

from scenarios import common
from scenarios.upgrade_setup import QS_NAME


def run(h):
    ok = common.open_plugin(h)
    f = h.form
    st = h.state("after_upgrade_open")
    h.shot("dock_after_upgrade", f)
    h.check("first_search_after_upgrade", ok)
    h.check("filters_filled", common.filters_filled(st))
    chk = st["form"].get("chk_auto_show") or {}
    h.log("auto_show_at_startup", **chk)  # A2: behaviour to be decided, recorded only

    available = f.cbb_quicksearch_use.findText(QS_NAME) >= 0
    h.check("quicksearch_from_371_available", available)
    if available:
        applied = common.search_and_wait(h, lambda: h.choose(f.cbb_quicksearch_use, text=QS_NAME))
        st = h.state("quicksearch_from_371_applied")
        h.shot("quicksearch_from_371_applied", f)
        h.check("quicksearch_from_371_applied", applied)
        owner = common.combo(st, "cbb_owner").get("current")
        h.check("quicksearch_owner_restored", owner != " - ", owner=owner)
    h.check("no_exception", not any(e["kind"] == "exception" for e in h.events))
