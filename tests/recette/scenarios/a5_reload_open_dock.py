"""A5: reloading the plugin (as an update from the plugin manager does) with the dock open must not
leave an orphan dock, and the reloaded plugin must work."""

from qgis.PyQt.QtWidgets import QDockWidget
from qgis.utils import iface, reloadPlugin

from harness.core import PLUGIN_KEY
from scenarios import common


def visible_isogeo_docks():
    docks = iface.mainWindow().findChildren(QDockWidget)
    return [d.windowTitle() for d in docks if d.isVisible() and "Isogeo" in d.windowTitle()]


def run(h):
    common.open_plugin(h)
    h.log("docks", before_reload=visible_isogeo_docks())
    reloadPlugin(PLUGIN_KEY)
    h.pump(1500)
    h.instrument_plugin()  # new plugin instance
    docks = visible_isogeo_docks()
    h.shot("after_reload")
    h.check("no_orphan_dock_after_reload", not docks, docks=docks)

    ok = common.open_plugin(h)
    st = h.state("reopened_after_reload")
    h.shot("reopened_after_reload")
    h.check("search_after_reload", ok)
    h.check("one_dock_after_reopen", len(visible_isogeo_docks()) == 1, docks=visible_isogeo_docks())
    h.check("filters_filled_after_reload", common.filters_filled(st))
