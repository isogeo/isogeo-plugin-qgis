"""A4: a sort order change must be kept in the last search, and the sort tooltip must follow it."""

from scenarios import common

LAST_SEARCH_NAMES = ("Dernière recherche", "Last search")


def run(h):
    common.open_plugin(h)
    common.ensure_results_shown(h)
    f = h.form
    index = f.cbb_ob.findData("title")
    common.search_and_wait(h, lambda: h.choose(f.cbb_ob, index=index))
    label = f.cbb_ob.itemText(index)
    tooltip = f.cbb_ob.toolTip()
    h.check("ob_tooltip_updated", label in tooltip, tooltip=tooltip, expected=label)
    current = f.qs_mng.get_quicksearches().get("_current", {})
    h.check("current_has_new_order", current.get("ob") == "title", ob=current.get("ob"))

    qs_mng = f.qs_mng
    common.close_dock(h)  # writes the last search from _current
    contents = qs_mng.get_quicksearches()
    last = next((contents[n] for n in LAST_SEARCH_NAMES if n in contents), {})
    h.check("last_search_has_new_order", last.get("ob") == "title", ob=last.get("ob"))
