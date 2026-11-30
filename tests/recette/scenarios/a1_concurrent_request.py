"""A1: a request sent while a search is in flight must not orphan the search reply.

The user changes a filter, then (before the reply arrives) opens the Settings tab and clicks "Change
user", which sends a "shares" request.
"""

from scenarios import common


def run(h):
    common.open_plugin(h)
    f = h.form
    since = h.signal_counts["search"]
    h.choose(f.cbb_owner, index=1)  # search request sent, reply not processed yet
    f.tabWidget.setCurrentWidget(f.tab_settings)
    h.click(f.btn_change_user)
    got = h.wait_signal("search", since, 30)
    h.settle()
    f.tabWidget.setCurrentWidget(f.tab_search)
    st = h.state("after_concurrent_requests")
    h.shot("dock_after_concurrent_requests", f)
    h.check("search_reply_handled", got)
    h.check("tab_search_reenabled", bool(st["form"]["tab_search_enabled"]))
    h.check("txt_input_editable", not st["form"]["txt_input"]["read_only"])
    h.plugin.authenticator.ui_auth_form.close()
