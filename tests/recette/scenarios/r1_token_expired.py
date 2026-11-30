"""Robustness: the API token becomes invalid during the session (expiry). The next search must
trigger a token renewal, be sent again and be displayed, the form ending enabled."""

from scenarios import common


def count(h, kind, **match):
    events = (e for e in h.events if e["kind"] == kind)
    return sum(1 for e in events if all(e.get(k) == v for k, v in match.items()))


def run(h):
    common.open_plugin(h)
    f = h.form
    h.plugin.api_requester.token = "Bearer expired-token-recette"
    tokens_before = count(h, "api_send", request_type="token")
    since = h.signal_counts["search"]
    h.choose(f.cbb_owner, index=1)
    owner = f.cbb_owner.itemText(1)
    got = h.wait_signal("search", since, 45)
    h.settle()
    st = h.state("after_token_renewal")
    h.shot("after_token_renewal", f)
    h.check("token_renewed", count(h, "api_send", request_type="token") > tokens_before)
    h.check("search_received_after_renewal", got)
    h.check("tab_search_enabled", bool(st["form"]["tab_search_enabled"]))
    h.check("owner_selection_kept", common.combo(st, "cbb_owner").get("current") == owner)
    h.check("no_exception", not any(e["kind"] == "exception" for e in h.events))
