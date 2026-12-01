"""C5 (1/2): after a search with "Map canvas" geofilter + keywords, then the same search without
them, the quicksearch QSettings must not keep the obsolete geofilter/keyword keys.

Run with --keep-profile, followed by c5_part2 (QGIS restart).
"""

from qgis.core import QgsRectangle
from qgis.PyQt.QtCore import QSettings, Qt
from qgis.utils import iface

from harness.core import enum_int
from scenarios import common

PREFIX = "isogeo/user/quicksearches/"
EXTENT_A = (2.0, 45.0, 3.0, 46.0)  # distinctive canvas extent, recognisable in part 2
STALE_KEYS = ("epsg", "extent", "coord", "keyword_0", "keyword_1")


def quicksearch_keys(name):
    s = QSettings()
    s.beginGroup(PREFIX + name)
    keys = sorted(s.allKeys())
    s.endGroup()
    return keys


def toggle_keyword(h, row, state):
    item = h.form.cbb_chck_kw.model().item(row)
    h.log("keyword", row=row, text=item.text(), state=enum_int(state))
    item.setCheckState(state)


def run(h):
    common.open_plugin(h)
    f = h.form
    iface.mapCanvas().setExtent(QgsRectangle(*EXTENT_A))
    iface.mapCanvas().refresh()
    h.pump(500)

    common.search_and_wait(h, lambda: h.choose(f.cbb_geofilter, data="mapcanvas"))
    # A checked keyword is moved on top after the refresh, so the next unchecked one is at row 1
    for row in (0, 1):
        common.search_and_wait(h, lambda: toggle_keyword(h, row, Qt.CheckState.Checked))
    st = h.state("with_geofilter_and_keywords")
    h.shot("with_geofilter_and_keywords", f)
    h.log("qsettings", name="_current", keys=quicksearch_keys("_current"))
    h.check("setup_keywords_checked", len(st["form"]["keywords"]["checked"]) == 2)

    common.search_and_wait(h, lambda: h.choose(f.cbb_geofilter, text=" - "))
    for _ in range(2):  # checked keywords sit on top: uncheck row 0 twice
        common.search_and_wait(h, lambda: toggle_keyword(h, 0, Qt.CheckState.Unchecked))
    st = h.state("without_geofilter_and_keywords")
    h.shot("without_geofilter_and_keywords", f)
    h.check("setup_keywords_unchecked", len(st["form"]["keywords"]["checked"]) == 0)

    json_current = f.qs_mng.get_quicksearches().get("_current", {})
    keys = quicksearch_keys("_current")
    h.log("qsettings", name="_current", keys=keys)
    stale = [k for k in keys if k in STALE_KEYS]
    h.check("json_current_clean", not any(k in json_current for k in STALE_KEYS))
    h.check("qsettings_current_clean", not stale, stale_keys=stale)
    # Closing QGIS (harness finish) writes "Dernière recherche" from _current
