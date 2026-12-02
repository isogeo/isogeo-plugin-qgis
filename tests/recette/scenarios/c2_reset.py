"""C2: clicking Reset must always leave a usable search form (filters filled, reset flag
cleared)."""

from scenarios import common


def run(h):
    common.open_plugin(h)
    f = h.form
    h.state("after_open")
    for i in (1, 2):
        sent = common.search_and_wait(h, lambda: h.click(f.btn_reinit))
        st = h.state("after_reset_{}".format(i))
        h.shot("after_reset_{}".format(i), f)
        h.check("reset_{}_search_sent".format(i), sent)
        h.check(
            "reset_{}_filters_filled".format(i), common.filters_filled(st),
            cbb_type=common.combo(st, "cbb_type"), cbb_ob=common.combo(st, "cbb_ob"),
        )
        h.check("reset_{}_hardReset_cleared".format(i), st["plugin"]["hardReset"] is False)

    # What the user does next: a text search
    f.txt_input.setText("commune")
    sent = common.search_and_wait(h, lambda: h.click(f.btn_search_go))
    st = h.state("after_text_search")
    h.shot("after_text_search", f)
    h.check("text_search_sent", sent)
    h.check("text_search_filters_filled", common.filters_filled(st))
