"""A/B (3.7.1 vs 4.0.0): from the default search results, add one layer of each available category
(data file, PostGIS, Oracle, WMS, WFS, WMTS, EFS, EMS) and record the outcome.

Up to MAX_TRIES candidates are tried per category (catalog data or servers can be broken
independently of the plugin); every attempt is recorded. Limitation prompts are answered "Yes".
"""

from qgis.PyQt.QtWidgets import QComboBox

from scenarios import common

MAX_PAGES = 20
MAX_TRIES = 3
SERVICES = ("wms", "wfs", "wmts", "efs", "ems")
CATEGORIES = SERVICES + ("postgis", "oracle", "file")
# "Data file" add option in the plugin languages (i18n/*.ts)
FILE_OPTIONS = ("data file", "donnée fichier", "datos del archivo", "arquivo de dados")


def category(option_text):
    prefix = option_text.split(" : ")[0].strip().lower()
    if prefix in SERVICES:
        return prefix
    if prefix.startswith("postgre"):
        return "postgis"
    if prefix.startswith("oracle"):
        return "oracle"
    return "file" if prefix.startswith(FILE_OPTIONS) else None


def row_options(widget):
    if isinstance(widget, QComboBox):
        return [widget.itemText(i) for i in range(widget.count())]
    return [widget.text()] if widget is not None and widget.isEnabled() else []


def succeeded(attempt):
    layers = attempt["layers"]
    return bool(layers) and all(lyr["valid"] for lyr in layers) and not attempt["exceptions"]


def try_page(h, attempts):
    """Try the add options of the current results page for categories still without success."""
    tbl = h.form.tbl_result
    for row in range(tbl.rowCount()):
        for index, option in enumerate(row_options(tbl.cellWidget(row, 3))):
            cat = category(option)
            tries = attempts.setdefault(cat, []) if cat else None
            if cat is None or any(succeeded(a) for a in tries) or len(tries) >= MAX_TRIES:
                continue
            title = tbl.cellWidget(row, 0).text()
            attempt = dict(title=title, option=option, **common.add_layer_from_row(h, row, index))
            tries.append(attempt)
            h.log("add_result", category=cat, **attempt)
            h.shot("added_{}_{}".format(cat, len(tries)))


def done(attempts):
    return all(
        any(succeeded(a) for a in attempts.get(c, [])) or len(attempts.get(c, [])) >= MAX_TRIES
        for c in CATEGORIES
    )


def run(h):
    h.log("corporate_ca_simulation", active=common.simulate_corporate_ca(h))  # C1
    common.open_plugin(h)
    common.ensure_results_shown(h)
    f = h.form
    attempts = {}
    for _ in range(MAX_PAGES):
        try_page(h, attempts)
        if done(attempts) or not f.btn_next.isEnabled():
            break
        common.search_and_wait(h, lambda: h.click(f.btn_next))
    h.log("categories", tried={c: len(a) for c, a in attempts.items()})
    for cat in CATEGORIES:
        tries = attempts.get(cat, [])
        if tries:
            keys = ("title", "option", "windows", "exceptions")
            summary = [{k: a[k] for k in keys} for a in tries]
            h.check("add_" + cat, any(succeeded(a) for a in tries), attempts=summary)
