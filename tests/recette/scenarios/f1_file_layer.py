"""Data file layer: a metadata pointing to a GeoJSON file reachable from the test workstation (seed:
tests/recette/data; QA: the metadata named FILE_MD_NAME); adding it must give a valid layer."""

from scenarios import common
from scenarios.ab_add_layers import row_options

FILE_MD_NAME = "contour-des-departements"


def run(h):
    common.open_plugin(h)
    f = h.form
    title = common.seed_fixtures(h, "file_geojson")[0]["title"] if common.seeded() else FILE_MD_NAME
    f.txt_input.setText(title)
    common.search_and_wait(h, lambda: h.click(f.btn_search_go))
    common.ensure_results_shown(h)
    st = h.state("file_md_search")
    h.shot("file_md_search", f)
    rows = st["form"]["results"]["rows"]
    row = common.find_row(f.tbl_result, title) if rows else None
    h.check("file_md_found", row is not None, rows=rows)
    if row is None:
        return
    h.log("add_options", options=row_options(f.tbl_result.cellWidget(row, 3)))
    result = common.add_layer_from_row(h, row)
    h.log("add_result", **result)
    h.shot("main_window_after_add")
    layers = result["layers"]
    h.check("file_layer_added", bool(layers), layers=layers, windows=result["windows"])
    h.check("file_layer_valid", bool(layers) and all(lyr["valid"] for lyr in layers))
    h.check("file_layer_provider_ogr", bool(layers) and layers[0]["provider"] == "ogr")
    h.check("no_exception", not result["exceptions"], exceptions=result["exceptions"])
