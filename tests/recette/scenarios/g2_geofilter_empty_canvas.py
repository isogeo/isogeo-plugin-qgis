"""G2: the "Map canvas" geographic filter while the canvas is empty (new project). The search sent
the canvas extent as a box, which has no valid value without any layer. Checked with the canvas in
WGS84 (coordinates sent as they are) and in Lambert 93 (transformed to WGS84 by the plugin)."""

from qgis.core import QgsCoordinateReferenceSystem, QgsProject
from qgis.utils import iface

from scenarios import common

CRS_CODES = (4326, 2154)


def box_has_area(box):
    """box=xmin,ymin,xmax,ymax: a non-empty WGS84 rectangle (rejects nan, inf and DBL_MAX)."""
    xmin, ymin, xmax, ymax = map(float, box[len("box="):].split(","))
    return -180 <= xmin < xmax <= 180 and -90 <= ymin < ymax <= 90


def check_canvas_filter(h, code):
    f = h.form
    QgsProject.instance().setCrs(QgsCoordinateReferenceSystem("EPSG:{}".format(code)))
    h.pump(500)
    common.search_and_wait(h, lambda: h.click(f.btn_reinit))  # geofilter back to none
    unfiltered = h.plugin.results_count
    url_before = h.state("reset_{}".format(code))["plugin"]["api_current_url"]
    sent = common.search_and_wait(h, lambda: h.choose(f.cbb_geofilter, data="mapcanvas"))
    url = h.state("canvas_filter_{}".format(code))["plugin"]["api_current_url"] or ""
    h.shot("canvas_filter_{}".format(code), f)
    canvas_crs = iface.mapCanvas().mapSettings().destinationCrs().authid()
    h.check("crs_{}_applied".format(code), canvas_crs == "EPSG:{}".format(code), crs=canvas_crs)
    # without a box the request equals the previous one: the plugin does not send it again
    h.check("search_handled_{}".format(code), sent or url == url_before, url=url)
    # an empty canvas has no extent: no box, or at least not a meaningless one
    box = next((p for p in url.split("&") if p.startswith("box=")), None)
    h.check("no_meaningless_box_{}".format(code), box is None or box_has_area(box), box=box)
    results = h.plugin.results_count
    h.check(
        "results_unfiltered_{}".format(code), results == unfiltered, results=results,
        unfiltered=unfiltered,
    )
    # re-applying the stored search moves the canvas to its extent: none must be stored here
    current = f.qs_mng.get_quicksearches().get("_current", {})
    stored = {k: current.get(k) for k in ("geofilter", "epsg", "extent", "coord")}
    h.check("no_null_extent_stored_{}".format(code), not stored["extent"], current=stored)


def run(h):
    QgsProject.instance().removeAllMapLayers()
    common.open_plugin(h)
    h.check("canvas_extent_empty", iface.mapCanvas().extent().isEmpty())
    for code in CRS_CODES:
        check_canvas_filter(h, code)
    # a geofilter without coordinates (e.g. the empty geofilter combobox right after a reset) must
    # not send "box=None"
    urls = [e["url"] or "" for e in h.events if e["kind"] == "api_send"]
    with_box = [u for u in urls if "box=" in u]
    h.check("no_box_none", not any("box=None" in u for u in with_box), urls=with_box)
    h.check("no_exception", not any(e["kind"] == "exception" for e in h.events))
