"""Building blocks shared by scenarios."""

import json
import os
from pathlib import Path

import certifi
import requests
from qgis.core import QgsProject
from qgis.PyQt.QtWidgets import QComboBox, QMessageBox


def simulate_corporate_ca(h, force=False):
    """If RECETTE_FOREIGN_CA=1 (or force): make `requests` (certifi) trust only one root unrelated
    to the tested services, like behind a corporate CA / SSL inspection proxy; QGIS keeps trusting
    them (Windows store). Returns True when the simulation is active."""
    if not force and os.environ.get("RECETTE_FOREIGN_CA") != "1":
        return False
    marker = "-----BEGIN CERTIFICATE-----"
    last_cert = marker + Path(certifi.where()).read_text(encoding="ascii").split(marker)[-1]
    bundle = Path(h.out) / "foreign_ca.pem"
    bundle.write_text(last_cert, encoding="ascii")
    os.environ["REQUESTS_CA_BUNDLE"] = str(bundle)
    try:
        requests.get("https://data.geopf.fr/wms-r", timeout=10)
        h.check("ca_simulation_effective", False)
    except requests.exceptions.SSLError:
        h.check("ca_simulation_effective", True)
    return True


def load_probe(h):
    """Catalog data found by the probe_catalog scenario (_runs/probe_latest.json)."""
    return json.loads((Path(h.out).parents[1] / "probe_latest.json").read_text(encoding="utf-8"))


def seeded():
    """Run on the dedicated acceptance catalog (run_recette.py --catalog seed)."""
    return os.environ.get("RECETTE_CATALOG") == "seed"


def seed_fixtures(h, *keys):
    """Seed manifest entries ({_id, title, type, format, wg}) of catalog_spec keys, in order."""
    path = Path(h.out).parents[1] / "seed_manifest.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))["metadata"]
    return [metadata[key] for key in keys]


def open_metadata(h, md_id: str, timeout: float = 30):
    """Same slot as a click on a result title; returns the metadata dialog once filled."""
    since = h.signal_counts["details"]
    h.plugin.send_details_request(md_id)
    ok = h.wait_signal("details", since, timeout)
    h.pump(800)
    return ok


def open_plugin(h, timeout: float = 90):
    """Click the toolbar icon and wait for the first search reply to be handled."""
    since = h.signal_counts["search"]
    h.plugin.actions[0].trigger()
    ok = h.wait_signal("search", since, timeout)
    h.settle()
    return ok


def search_and_wait(h, action, timeout: float = 20):
    """Run a UI action and wait for the search reply it should trigger; False if none came."""
    since = h.signal_counts["search"]
    action()
    ok = h.wait_signal("search", since, timeout)
    h.settle()
    return ok


def combo(state, name):
    form = state["form"] or {}
    return form.get("combos", {}).get(name, {})


def filters_filled(state):
    """Advanced search filters are populated (the type filter always has several items)."""
    return combo(state, "cbb_type").get("count", 0) > 1


def ensure_results_shown(h):
    """4.0.0: tick the auto-show checkbox if needed; 3.7.1: click the "Show results" button."""
    f = h.form
    if hasattr(f, "chk_auto_show"):
        if not f.chk_auto_show.isChecked():
            search_and_wait(h, lambda: h.click(f.chk_auto_show))
    elif hasattr(f, "btn_show"):
        search_and_wait(h, lambda: h.click(f.btn_show))


def find_row(tbl, title):
    """Row of the results table whose title button matches `title` (exact match first); whitespace
    is normalized, the plugin wraps long titles with line breaks."""

    def norm(text):
        return " ".join(text.split()).lower()

    rows = range(tbl.rowCount())
    texts = [(r, norm(tbl.cellWidget(r, 0).text())) for r in rows if tbl.cellWidget(r, 0)]
    for r, text in texts:
        if text == norm(title):
            return r
    return next((r for r, text in texts if norm(title) in text), None)


def trigger_add(h, widget, option_index=0):
    """Use the "add" widget of a results row (single button or combobox of add options)."""
    if isinstance(widget, QComboBox):
        h.log("add_options", items=[widget.itemText(i) for i in range(widget.count())])
        return h.choose(widget, index=option_index)
    return h.click(widget, "add_button")


def add_layer_from_row(h, row, option_index=0, timeout=90):
    """Trigger the add widget of `row`; return the new layers and what happened meanwhile."""
    project = QgsProject.instance()
    before = set(project.mapLayers())
    n_events = len(h.events)
    h.answer_next(QMessageBox.StandardButton.Yes)  # "security limitation" prompt: add anyway
    trigger_add(h, h.form.tbl_result.cellWidget(row, 3), option_index)
    h.answers.clear()
    h.wait_until(
        lambda: set(project.mapLayers()) - before
        or any(e["kind"] in ("exception", "window_opened") for e in h.events[n_events:]),
        timeout, "layer added or error",
    )
    h.pump(2000)
    new = [project.mapLayer(i) for i in set(project.mapLayers()) - before]
    events = h.events[n_events:]
    windows = [e for e in events if e["kind"] == "window_opened"]
    return {
        "layers": [
            {"name": lyr.name(), "provider": lyr.providerType(), "valid": lyr.isValid()}
            for lyr in new
        ],
        "exceptions": [e["message"] for e in events if e["kind"] == "exception"],
        "windows": [e.get("text") or e.get("title") for e in windows],
        "errors": [e["message"] for e in events if e["kind"] == "plugin_log"],
    }


def close_dock(h):
    h.form.close()  # same close event as the dock's [x] button
    return h.wait_until(lambda: h.form is None, 10, "dock closed")
