"""W1: adding a WFS layer while the map canvas is empty (new project) must work. The plugin
restricts the WFS request to the canvas extent (BBOX), which has no valid value without any layer.

Seed catalog: the dataset published in WFS; QA catalog: the first WFS add option of the results.
"""

from qgis.core import QgsProject
from qgis.utils import iface

from scenarios import common
from scenarios.ab_add_layers import MAX_PAGES, category, row_options

NULL_EXTENT = "1.79769313"  # DBL_MAX prefix: a null canvas extent written into a BBOX


def seed_wfs_row(h):
    f = h.form
    (md,) = common.seed_fixtures(h, "srv_ds_wfs")
    f.txt_input.setText(md["title"])
    common.search_and_wait(h, lambda: h.click(f.btn_search_go))
    common.ensure_results_shown(h)
    return common.find_row(f.tbl_result, md["title"]), 0


def qa_wfs_row(h):
    f = h.form
    common.ensure_results_shown(h)
    for _ in range(MAX_PAGES):
        for row in range(f.tbl_result.rowCount()):
            for index, option in enumerate(row_options(f.tbl_result.cellWidget(row, 3))):
                if category(option) == "wfs":
                    return row, index
        if not f.btn_next.isEnabled():
            break
        common.search_and_wait(h, lambda: h.click(f.btn_next))
    return None, None


def add_and_get_sources(h, row, index):
    """Add the layer of the row; return the add result and the sources of the new layers (not logged
    by common.add_layer_from_row: database sources hold passwords)."""
    project = QgsProject.instance()
    before = set(project.mapLayers())
    result = common.add_layer_from_row(h, row, index)
    return result, [project.mapLayer(i).source() for i in set(project.mapLayers()) - before]


def check_bbox_with_extent(h, row, index):
    """Once the canvas shows a layer, the same WFS is restricted to the canvas extent again."""
    h.log("canvas_after_first_add", extent=iface.mapCanvas().extent().toString())
    result, sources = add_and_get_sources(h, row, index)
    h.log("second_add", **result)
    bbox_kept = any("BBOX=" in s and NULL_EXTENT not in s for s in sources)
    h.check("bbox_kept_with_canvas_extent", bbox_kept, sources=sources)


def run(h):
    QgsProject.instance().removeAllMapLayers()
    common.open_plugin(h)
    extent = iface.mapCanvas().extent()
    h.check("canvas_extent_empty", extent.isEmpty(), extent=extent.toString())
    row, index = seed_wfs_row(h) if common.seeded() else qa_wfs_row(h)
    h.check("wfs_option_found", row is not None)
    if row is None:
        return
    h.log("wfs_row", title=h.form.tbl_result.cellWidget(row, 0).text(), option_index=index)
    result, sources = add_and_get_sources(h, row, index)
    h.log("add_result", **result)
    h.shot("after_add")
    layers = result["layers"]
    # an empty canvas has a null extent: it must not end up in the request as a BBOX
    h.check("no_null_extent_bbox", not any(NULL_EXTENT in s for s in sources), sources=sources)
    h.check("no_exception", not result["exceptions"], exceptions=result["exceptions"])
    h.check("wfs_layer_added", bool(layers) and all(lyr["valid"] for lyr in layers), layers=layers)
    if layers:
        check_bbox_with_extent(h, row, index)
