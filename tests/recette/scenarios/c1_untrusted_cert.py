"""C1: adding a layer from an HTTPS geoservice whose certificate is rejected by `requests` (certifi)
but accepted by QGIS (Windows store) must work, as it did in 3.7.1 (verify=False). One check per
service format:
- seed catalog: one dataset per format, `requests` made to reject every certificate (simulated
  corporate CA), deterministic;
- QA catalog: services found by probe_catalog (formats without candidate are only logged).
"""

from scenarios import common

FORMATS = ("wms", "wfs", "wmts", "efs", "ems")
MAX_TRIES = 2  # QA catalog: a service can be broken independently of the plugin


def candidates(h):
    """Format -> metadata to try ({_id, title, type, ...})."""
    if common.seeded():
        keys = ["srv_ds_" + fmt for fmt in FORMATS]
        return {fmt: [md] for fmt, md in zip(FORMATS, common.seed_fixtures(h, *keys))}
    probe = common.load_probe(h)["requests_ssl_fail_qgis_ok"]
    return {fmt: [s for s in probe if s.get("format") == fmt][:MAX_TRIES] for fmt in FORMATS}


def try_add(h, md):
    f = h.form
    md_type = "type:service" if md["type"] == "service" else "type:dataset"
    common.search_and_wait(h, lambda: h.click(f.btn_reinit))
    common.search_and_wait(h, lambda: h.choose(f.cbb_type, data=md_type))
    f.txt_input.setText(md["title"])
    common.search_and_wait(h, lambda: h.click(f.btn_search_go))
    common.ensure_results_shown(h)
    row = common.find_row(f.tbl_result, md["title"])
    if row is None:
        return {"row_found": False, "layers": [], "exceptions": []}
    return dict(row_found=True, **common.add_layer_from_row(h, row))


def succeeded(result):
    layers = result["layers"]
    return bool(layers) and all(lyr["valid"] for lyr in layers) and not result["exceptions"]


def run(h):
    if common.seeded():
        h.check("requests_rejects_certificates", common.simulate_corporate_ca(h, force=True))
    common.open_plugin(h)
    for fmt, targets in candidates(h).items():
        if not targets:
            h.log("no_candidate", format=fmt)
            continue
        attempts = []
        for md in targets:
            result = try_add(h, md)
            attempts.append(dict(title=md["title"], **result))
            h.log("add_result", format=fmt, **attempts[-1])
            h.shot("added_{}_{}".format(fmt, len(attempts)))
            if succeeded(result):
                break
        keys = ("title", "row_found", "layers", "exceptions", "windows")
        summary = [{k: a.get(k) for k in keys} for a in attempts]
        h.check("add_" + fmt, succeeded(attempts[-1]), attempts=summary)
