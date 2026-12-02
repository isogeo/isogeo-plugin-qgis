"""Upgrade 1/2 (run on 3.7.1): a user saves a quicksearch and uses the plugin, then quits QGIS.

Run: --keep-profile --scenarios upgrade_setup,upgrade_check --refs 3.7.1,worktree
"""

from scenarios import common

QS_NAME = "QS_from_371"


def run(h):
    common.open_plugin(h)
    f = h.form
    common.search_and_wait(h, lambda: h.choose(f.cbb_owner, index=1))
    h.log("owner_selected", owner=f.cbb_owner.currentText())
    f.qs_mng.dlg_new.txt_quicksearch_name.setText(QS_NAME)
    f.qs_mng.dlg_new.accept()
    h.pump(500)
    common.ensure_results_shown(h)
    st = h.state("before_quit")
    h.shot("dock_371", f)
    h.check("quicksearch_saved", f.cbb_quicksearch_use.findText(QS_NAME) >= 0)
    h.log("expected_owner", owner=common.combo(st, "cbb_owner").get("current"))
