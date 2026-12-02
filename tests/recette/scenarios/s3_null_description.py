"""S3: adding a layer from a metadata whose limitation has a null description (seed: the full sheet;
QA: data found by probe_catalog) must not raise an exception; the limitation message is recorded."""

from scenarios import common


def run(h):
    if common.seeded():
        candidates = common.seed_fixtures(h, "md_full")
    else:
        candidates = common.load_probe(h)["lim_null_description"]
    common.open_plugin(h)
    f = h.form
    for md in candidates:
        f.txt_input.setText(md["title"])
        common.search_and_wait(h, lambda: h.click(f.btn_search_go))
        common.ensure_results_shown(h)  # 3.7.1: results are shown on demand after each search
        row = common.find_row(f.tbl_result, md["title"])
        widget = f.tbl_result.cellWidget(row, 3) if row is not None else None
        if widget is not None and widget.isEnabled():
            break
    else:
        h.check("addable_candidate_found", False)
        return
    h.log("candidate", **md)
    result = common.add_layer_from_row(h, row)
    bar = [e for e in h.events if e["kind"] == "message_bar"]
    h.log("add_result", last_message_bar=bar[-1] if bar else None, **result)
    h.shot("after_add")
    h.check("no_exception", not result["exceptions"], exceptions=result["exceptions"])
    texts = result["windows"] + [b["text"] for b in bar]
    h.check("no_none_displayed", not any("None" in (t or "") for t in texts), texts=texts[-3:])
