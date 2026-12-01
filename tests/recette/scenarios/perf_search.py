"""Performance: filters, text searches, keyword, pagination, sort, auto-show checkbox and reset,
with results displayed."""

from qgis.PyQt.QtCore import Qt

from scenarios import common, perf_common
from scenarios.perf_common import timed_search, timed_ui


def text_search(h, text):
    h.form.txt_input.setText(text)
    h.click(h.form.btn_search_go)


def set_first_keyword(h, state):
    h.form.cbb_chck_kw.model().item(0).setCheckState(state)


def run(h):
    common.open_plugin(h)
    perf_common.show_results(h)
    h.start_perf()
    f = h.form
    for index in (1, 2, 0):
        timed_search(h, "filter_owner_{}".format(index), lambda: h.choose(f.cbb_owner, index=index))
    timed_search(h, "filter_format_1", lambda: h.choose(f.cbb_format, index=1))
    timed_search(h, "filter_format_0", lambda: h.choose(f.cbb_format, index=0))
    for text in ("commune", "eau", ""):
        timed_search(h, "text_search_'{}'".format(text), lambda: text_search(h, text))
    timed_search(h, "keyword_check", lambda: set_first_keyword(h, Qt.CheckState.Checked))
    timed_search(h, "keyword_uncheck", lambda: set_first_keyword(h, Qt.CheckState.Unchecked))
    for page in range(1, 4):
        timed_search(h, "next_page_{}".format(page), lambda: h.click(f.btn_next))
    timed_search(h, "previous_page", lambda: h.click(f.btn_previous))
    for data in ("title", "relevance"):
        timed_search(h, "sort_{}".format(data), lambda: h.choose(f.cbb_ob, data=data))
    timed_ui(h, "auto_show_off", lambda: h.click(f.chk_auto_show))
    timed_search(h, "auto_show_on", lambda: h.click(f.chk_auto_show))
    timed_search(h, "reset", lambda: h.click(f.btn_reinit))
