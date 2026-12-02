"""C5 (1/2) variant: same as c5_part1, then a final text search so that the last search differs from
the default one (applying it in c5_part2 is then not skipped)."""

from scenarios import c5_part1, common


def run(h):
    c5_part1.run(h)
    h.form.txt_input.setText("commune")
    common.search_and_wait(h, lambda: h.click(h.form.btn_search_go))
    h.state("final_text_search")
