"""A3: in the metadata sheet, alias labels (cell widgets of column 1) must follow column
resizing."""

from scenarios import common


def label_alignment(tbl):
    """Return (checked_labels, misaligned_rows) comparing each alias label to its cell rectangle."""
    checked, rows = 0, []
    for r in range(tbl.rowCount()):
        label = tbl.cellWidget(r, 1)
        if label is None or not label.isVisible():
            continue
        checked += 1
        cell = tbl.visualRect(tbl.model().index(r, 1))
        if abs(label.geometry().x() - cell.x()) > 2 or abs(label.geometry().y() - cell.y()) > 2:
            rows.append({"row": r, "label": label.geometry().getRect(), "cell": cell.getRect()})
    return checked, rows


def run(h):
    if common.seeded():  # 12 attributes: long names, aliases, empty and missing aliases
        (md,) = common.seed_fixtures(h, "md_full")
    else:
        candidates = common.load_probe(h)["vector_with_attributes"]
        md = max(candidates, key=lambda m: (m.get("aliases", 0), m["n"]))
    h.log("metadata_chosen", **md)
    common.open_plugin(h)
    h.check("details_received", common.open_metadata(h, md["_id"]))
    dlg = h.plugin.md_display.complete_md
    dlg.li_menu.setCurrentRow(1)  # "Attributes" page
    h.pump(500)
    tbl = dlg.tbl_attributes
    h.shot("attributes_before_resize", dlg)
    checked, rows = label_alignment(tbl)
    h.check("labels_checked_before", checked > 0, checked=checked)
    h.check("aligned_before_resize", not rows, rows=rows[:5])

    header = tbl.horizontalHeader()
    header.resizeSection(0, header.sectionSize(0) + 150)
    h.pump(800)
    h.shot("attributes_after_resize", dlg)
    checked, rows = label_alignment(tbl)
    h.check("labels_checked_after", checked > 0, checked=checked)
    h.check("alias_labels_follow_resize", not rows, rows=rows[:5], misaligned=len(rows))
    dlg.close()
