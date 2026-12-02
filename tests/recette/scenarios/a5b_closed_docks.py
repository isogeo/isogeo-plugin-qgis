"""A5 bis: closing the dock must not leave it in the QGIS window (hidden), neither after
close/reopen cycles nor after a plugin reload done while the dock is closed. All Isogeo QDockWidget
children of the main window are counted, visible or not."""

from qgis.PyQt.QtWidgets import QDockWidget
from qgis.utils import iface, reloadPlugin

from harness.core import PLUGIN_KEY
from scenarios import common


def isogeo_docks():
    docks = iface.mainWindow().findChildren(QDockWidget)
    return [(d.windowTitle(), d.isVisible()) for d in docks if "Isogeo" in d.windowTitle()]


def run(h):
    common.open_plugin(h)
    h.log("docks", step="opened", docks=isogeo_docks())
    for cycle in (1, 2):
        common.close_dock(h)
        h.pump(500)  # lets a deleteLater() happen
        h.log("docks", step="closed_{}".format(cycle), docks=isogeo_docks())
        common.open_plugin(h)
        h.log("docks", step="reopened_{}".format(cycle), docks=isogeo_docks())
    docks = isogeo_docks()
    h.check("single_dock_after_cycles", len(docks) == 1, docks=docks)

    common.close_dock(h)
    reloadPlugin(PLUGIN_KEY)
    h.pump(1500)
    h.instrument_plugin()
    docks = isogeo_docks()
    h.check("no_dock_left_after_reload_while_closed", not docks, docks=docks)
    common.open_plugin(h)
    docks = isogeo_docks()
    h.check("single_dock_after_reload_and_reopen", len(docks) == 1, docks=docks)
    h.check("no_exception", not any(e["kind"] == "exception" for e in h.events))
