"""C5 (2/2): after the QGIS restart, applying the last search must not restore the obsolete
geofilter extent nor keywords from part 1."""

from qgis.utils import iface

from scenarios import common
from scenarios.c5_part1 import STALE_KEYS, quicksearch_keys

LAST_SEARCH_NAMES = ("Dernière recherche", "Last search")


def run(h):
    for name in ("_current",) + LAST_SEARCH_NAMES:
        h.log("qsettings", name=name, keys=quicksearch_keys(name))
    common.open_plugin(h)
    f = h.form
    last = next((n for n in LAST_SEARCH_NAMES if f.cbb_quicksearch_use.findText(n) >= 0), None)
    h.check("last_search_available", last is not None)
    if last is None:
        return
    content = f.qs_mng.get_quicksearches().get(last, {})
    h.log("last_search_content", name=last, content=content)
    stale = [k for k in STALE_KEYS if k in content]
    h.check("last_search_content_clean", not stale, stale=stale)

    extent_before = iface.mapCanvas().extent().toString(3)
    common.search_and_wait(h, lambda: h.choose(f.cbb_quicksearch_use, text=last))
    st = h.state("last_search_applied")
    h.shot("last_search_applied", f)
    h.shot("main_window_last_search_applied")
    extent_after = iface.mapCanvas().extent().toString(3)
    unchanged = extent_before == extent_after
    h.check("canvas_extent_unchanged", unchanged, before=extent_before, after=extent_after)
    checked = st["form"]["keywords"]["checked"]
    h.check("no_keyword_checked", not checked, checked=checked)
    h.check("geofilter_none", common.combo(st, "cbb_geofilter").get("current") == " - ")
