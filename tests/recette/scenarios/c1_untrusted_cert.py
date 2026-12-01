"""C1: adding a layer from an HTTPS geoservice whose certificate is rejected by `requests` (certifi)
but accepted by QGIS (Windows store) must work, as it did in 3.7.1 (verify=False)."""

from scenarios import common

GEOSERVICE_FORMATS = ("wms", "wfs", "wmts", "efs", "ems")


def run(h):
    if common.seeded():  # needs real third-party services with such certificates
        h.log("skipped", reason="needs the shared QA catalog (run without --catalog seed)")
        return
    candidates = common.load_probe(h)["requests_ssl_fail_qgis_ok"]
    targets = [s for s in candidates if s.get("format") in GEOSERVICE_FORMATS]
    h.check("test_service_available", bool(targets))
    if not targets:
        return
    target = targets[0]
    h.log("target_service", **target)

    common.open_plugin(h)
    f = h.form
    common.search_and_wait(h, lambda: h.click(f.btn_reinit))
    common.search_and_wait(h, lambda: h.choose(f.cbb_type, data="type:service"))
    f.txt_input.setText(target["title"])
    common.search_and_wait(h, lambda: h.click(f.btn_search_go))
    common.ensure_results_shown(h)
    h.state("service_search")
    h.shot("service_search", f)
    row = common.find_row(f.tbl_result, target["title"])
    h.check("service_row_found", row is not None)
    if row is None:
        return
    result = common.add_layer_from_row(h, row)
    h.log("add_result", **result)
    h.shot("main_window_after_add")
    h.check("no_exception", not result["exceptions"], exceptions=result["exceptions"])
    h.check("layer_added", bool(result["layers"]), layers=result["layers"])
    h.check("layer_valid", bool(result["layers"]) and all(lyr["valid"] for lyr in result["layers"]))
