"""A/B (3.7.1 vs 4.0.0): open the metadata sheet of samples of every metadata type (plus those with
a null limitation description) and capture every page; record exceptions and page texts."""

from qgis.PyQt.QtWidgets import QLabel

from scenarios import common


def page_texts(dlg):
    """Visible text of the sheet labels, to compare between versions."""
    return {
        lbl.objectName(): lbl.text()[:300]
        for lbl in dlg.findChildren(QLabel)
        if lbl.objectName().startswith(("val_", "lbl_title")) and lbl.text()
    }


SEED_SAMPLES = (
    "file_shp", "file_geotiff", "pg_nogeo", "md_resource", "srv_wms", "md_full", "md_minimal",
)


def run(h):
    if common.seeded():
        samples = common.seed_fixtures(h, *SEED_SAMPLES)
    else:
        probe = common.load_probe(h)
        samples = [md for mds in probe["samples"].values() for md in mds]
        samples += probe["lim_null_description"][:2]
    common.open_plugin(h)
    dlg = h.plugin.md_display.complete_md
    for md in samples:
        n_events = len(h.events)
        received = common.open_metadata(h, md["_id"])
        for page in range(dlg.li_menu.count()):
            if not dlg.li_menu.item(page).isHidden():
                dlg.li_menu.setCurrentRow(page)
                h.pump(150)
                h.shot("{}_{}_p{}".format(md["type"], md["_id"][:6], page), dlg)
        h.log("sheet", texts=page_texts(dlg), **md)
        exceptions = [e["message"] for e in h.events[n_events:] if e["kind"] == "exception"]
        name = "sheet_{}_{}".format(md["type"], md["_id"][:6])
        h.check(name, received and not exceptions, exceptions=exceptions, title=md["title"])
        dlg.li_menu.setCurrentRow(0)
        dlg.close()
        h.pump(300)
