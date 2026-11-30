"""Data file layer: the QA metadata named FILE_MD_NAME points to a GeoJSON file reachable from the
test workstation; adding it from the results must give a valid layer."""

from scenarios import common
from scenarios.ab_add_layers import row_options

FILE_MD_NAME = "contour-des-departements"


def run(h):
    common.open_plugin(h)
    f = h.form
    f.txt_input.setText(FILE_MD_NAME)
    common.search_and_wait(h, lambda: h.click(f.btn_search_go))
    common.ensure_results_shown(h)
    st = h.state("file_md_search")
    h.shot("file_md_search", f)
    rows = st["form"]["results"]["rows"]
    h.check("file_md_found", len(rows) >= 1, rows=rows)
    if not rows:
        return
    h.log("add_options", options=row_options(f.tbl_result.cellWidget(0, 3)))
    result = common.add_layer_from_row(h, 0)
    h.log("add_result", **result)
    h.shot("main_window_after_add")
    layers = result["layers"]
    h.check("file_layer_added", bool(layers), layers=layers, windows=result["windows"])
    h.check("file_layer_valid", bool(layers) and all(lyr["valid"] for lyr in layers))
    h.check("file_layer_provider_ogr", bool(layers) and layers[0]["provider"] == "ogr")
    h.check("no_exception", not result["exceptions"], exceptions=result["exceptions"])
