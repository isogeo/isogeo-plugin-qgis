"""Performance: opening the metadata sheets of the first results (title button click)."""

from scenarios import common, perf_common

SHEETS = 5


def run(h):
    common.open_plugin(h)
    perf_common.show_results(h)
    h.start_perf()
    tbl = h.form.tbl_result
    dlg = h.plugin.md_display.complete_md
    for row in range(min(SHEETS, tbl.rowCount())):
        since = h.signal_counts["details"]
        with h.timed("open_sheet_{}".format(row)):
            tbl.cellWidget(row, 0).click()
            h.wait_signal("details", since, 30)
            h.pump(perf_common.UI_SETTLE_MS)
        perf_common.timed_ui(h, "close_sheet_{}".format(row), dlg.close)
