"""C4: re-selecting the active quicksearch must not make the next search rewrite the form."""

from scenarios import common

QS_NAME = "QS_recette_A"


def run(h):
    common.open_plugin(h)
    f = h.form

    # Quicksearch A = startup search + first owner
    common.search_and_wait(h, lambda: h.choose(f.cbb_owner, index=1))
    owner_a = f.cbb_owner.currentText()
    f.qs_mng.dlg_new.txt_quicksearch_name.setText(QS_NAME)
    f.qs_mng.dlg_new.accept()
    h.pump(500)
    h.state("quicksearch_saved")

    # Move away from A, then apply A
    common.search_and_wait(h, lambda: h.choose(f.cbb_owner, index=0))
    applied = common.search_and_wait(h, lambda: h.choose(f.cbb_quicksearch_use, text=QS_NAME))
    st = h.state("qs_applied")
    h.check("qs_applied_search_sent", applied)
    h.check("qs_applied_owner", common.combo(st, "cbb_owner").get("current") == owner_a)

    # Re-select A (a skipped request is fine), then change another filter
    reclick_sent = common.search_and_wait(
        h, lambda: h.choose(f.cbb_quicksearch_use, text=QS_NAME), timeout=8
    )
    h.state("qs_reclicked")
    h.log("note", reclick_search_sent=reclick_sent)
    fmt = f.cbb_format.itemText(1)
    common.search_and_wait(h, lambda: h.choose(f.cbb_format, index=1))
    st = h.state("after_filter_change")
    h.shot("after_filter_change", f)
    h.check(
        "format_selection_kept", common.combo(st, "cbb_format").get("current") == fmt,
        expected=fmt, actual=common.combo(st, "cbb_format").get("current"),
    )
    h.check("owner_still_a", common.combo(st, "cbb_owner").get("current") == owner_a)
    h.check("savedSearch_cleared", st["plugin"]["savedSearch"] == "")
