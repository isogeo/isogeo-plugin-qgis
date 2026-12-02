"""Quicksearch management: save, rename, rename onto an existing name (overwrite prompt answered
"Yes"), delete. After each step the comboboxes, the JSON content and the QSettings group must agree
(no leftover group nor obsolete key)."""

from qgis.PyQt.QtWidgets import QMessageBox

from scenarios import common
from scenarios.c5_part1 import quicksearch_keys

A, B, C = "QS_recette_A", "QS_recette_B", "QS_recette_C"


def save(h, name, owner_index):
    f = h.form
    common.search_and_wait(h, lambda: h.choose(f.cbb_owner, index=owner_index))
    f.qs_mng.dlg_new.txt_quicksearch_name.setText(name)
    f.qs_mng.dlg_new.accept()
    h.pump(500)


def rename(h, old, new, overwrite_answer=None):
    f = h.form
    h.choose(f.cbb_quicksearch_edit, text=old)
    f.qs_mng.dlg_rename.txt_quicksearch_rename.setText(new)
    if overwrite_answer is not None:
        h.answer_next(overwrite_answer)
    f.qs_mng.dlg_rename.accept()
    h.pump(800)


def consistent(h, label, present, absent):
    f = h.form
    names = [f.cbb_quicksearch_use.itemText(i) for i in range(f.cbb_quicksearch_use.count())]
    content = f.qs_mng.get_quicksearches()
    for name in present:
        h.check("{}_{}_listed".format(label, name), name in names and name in content)
        h.check("{}_{}_in_qsettings".format(label, name), bool(quicksearch_keys(name)))
    for name in absent:
        h.check("{}_{}_gone".format(label, name), name not in names and name not in content)
        keys = quicksearch_keys(name)
        h.check("{}_{}_qsettings_gone".format(label, name), not keys, keys=keys)


def run(h):
    common.open_plugin(h)
    f = h.form
    save(h, A, 1)
    save(h, C, 2)
    consistent(h, "saved", [A, C], [])
    owner_c = f.qs_mng.get_quicksearches()[C].get("owners")

    rename(h, A, B)
    consistent(h, "renamed", [B, C], [A])

    rename(h, B, C, overwrite_answer=QMessageBox.StandardButton.Yes)  # overwrite C with B
    consistent(h, "overwritten", [C], [B])
    new_owner_c = f.qs_mng.get_quicksearches()[C].get("owners")
    h.check("overwrite_took_b_content", new_owner_c != owner_c, before=owner_c, after=new_owner_c)

    f.tabWidget.setCurrentWidget(f.tab_settings)  # the delete button lives in the Settings tab
    h.choose(f.cbb_quicksearch_edit, text=C)
    h.check("delete_clicked", h.click(f.btn_delete_sr))
    h.pump(500)
    f.tabWidget.setCurrentWidget(f.tab_search)
    consistent(h, "deleted", [], [C])
    h.check("no_exception", not any(e["kind"] == "exception" for e in h.events))
