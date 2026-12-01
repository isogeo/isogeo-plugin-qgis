"""Performance: Settings tab, collapsible sections, authentication form."""

from scenarios import common, perf_common
from scenarios.perf_common import timed_ui


def toggle(group):
    group.setCollapsed(not group.isCollapsed())


def toggle_twice(h, label, group):
    for i in range(1, 3):
        timed_ui(h, "{}_toggle_{}a".format(label, i), lambda: toggle(group))
        timed_ui(h, "{}_toggle_{}b".format(label, i), lambda: toggle(group))


def run(h):
    common.open_plugin(h)
    h.start_perf()
    f = h.form
    auth_form = h.plugin.authenticator.ui_auth_form
    timed_ui(h, "show_settings_tab", lambda: f.tabWidget.setCurrentWidget(f.tab_settings))
    toggle_twice(h, "settings_section", f.mGroupBox)
    since = h.signal_counts["shares"]
    with h.timed("open_auth_form"):
        h.click(f.btn_change_user)
        h.wait_until(auth_form.isVisible, 20, "auth form shown")
        h.pump(perf_common.UI_SETTLE_MS)
    h.wait_signal("shares", since, 30)
    h.settle(quiet_ms=800)
    timed_ui(h, "close_auth_form", auth_form.close)
    timed_ui(h, "show_search_tab", lambda: f.tabWidget.setCurrentWidget(f.tab_search))
    toggle_twice(h, "filters_section", f.grp_filters)
