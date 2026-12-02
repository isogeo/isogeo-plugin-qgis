"""Robustness: the network fails during the session, then comes back. Observation scenario: the
outcome (messages, form state, recovery) is compared between versions, not judged on its own.

Phase "proxy": QGIS network goes through a refused proxy (proxy error branch). Phase "dns": the API
host does not resolve (no network / DNS failure, unknown error branch). After each phase the network
is restored and the user tries a new search.
"""

from qgis.core import QgsNetworkAccessManager
from qgis.PyQt.QtNetwork import QNetworkProxy

from scenarios import common

DEAD_PROXY = QNetworkProxy(QNetworkProxy.ProxyType.HttpProxy, "127.0.0.1", 9)


def observe(h, label):
    st = h.state(label)
    h.shot(label, h.form)
    form = st["form"] or {}
    bar = [e["text"] for e in h.events if e["kind"] == "message_bar"]
    h.log(
        "observation", label=label, tab_search_enabled=form.get("tab_search_enabled"),
        plugin_active=st["plugin"]["pluginIsActive"], last_message=bar[-1] if bar else None,
    )
    return st


def failing_search(h, label, index):
    """A filter change while the network is broken: no search reply is expected."""
    since = h.signal_counts["api"]
    h.choose(h.form.cbb_owner, index=index)
    h.wait_until(lambda: h.signal_counts["api"] > since, 70, label + " error signal")
    h.pump(1500)
    return observe(h, label + "_during_failure")


def recover(h, label):
    """Network back: the user retries with the search button (if usable)."""
    h.form.txt_input.setText("recette " + label)
    sent = common.search_and_wait(h, lambda: h.click(h.form.btn_search_go), timeout=30)
    st = observe(h, label + "_after_recovery")
    h.check(label + "_search_after_recovery", sent)
    enabled = bool((st["form"] or {}).get("tab_search_enabled"))
    h.check(label + "_form_enabled_after_recovery", enabled)


def run(h):
    common.open_plugin(h)
    nam = QgsNetworkAccessManager.instance()
    requester = h.plugin.api_requester

    nam.setProxy(DEAD_PROXY)
    failing_search(h, "proxy", 1)
    nam.setupDefaultProxyAndCache()  # back to the QGIS proxy settings (no proxy here)
    recover(h, "proxy")

    base = requester.api_url_base
    requester.api_url_base = base.replace("isogeo.com", "isogeo.invalid")
    failing_search(h, "dns", 2)
    requester.api_url_base = base
    recover(h, "dns")
    h.check("no_exception", not any(e["kind"] == "exception" for e in h.events))
