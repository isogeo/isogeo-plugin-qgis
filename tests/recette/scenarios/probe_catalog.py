"""Probe the QA catalog to find test data for data-dependent findings (writes
_runs/probe_latest.json).

- C6: legal limitations without "restriction", limitations with null description, contacts without
  role;
- A3: vector datasets with feature attributes;
- C1: HTTPS geoservices whose certificate is rejected by `requests` (certifi) but accepted by QGIS.
"""

import json
import os
from pathlib import Path

import requests
from qgis.core import QgsNetworkAccessManager
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtNetwork import QNetworkReply, QNetworkRequest

from harness.core import enum_int
from scenarios import common

INCLUDES = "limitations,contacts,feature-attributes,serviceLayers"
PAGE = 100
MAX_SERVICES = 400
SAMPLES_PER_TYPE = 3


def previous_tls(out_file: Path):
    """TLS results of a previous probe, reused unless RECETTE_PROBE_TLS=1 (they take ~10 min)."""
    if os.environ.get("RECETTE_PROBE_TLS") == "1" or not out_file.is_file():
        return None
    return json.loads(out_file.read_text(encoding="utf-8")).get("tls")


def api_get(h, url):
    request = QNetworkRequest(QUrl(url))
    request.setRawHeader(b"Authorization", h.plugin.api_requester.token.encode())
    reply = QgsNetworkAccessManager.instance().blockingGet(request)
    return json.loads(bytes(reply.content()).decode("utf-8"))


def fetch_all(h):
    search_url = h.plugin.api_requester.api_url_base + "/resources/search?_include={}&_limit={}"
    results, offset, total = [], 0, None
    while total is None or offset < total:
        page = api_get(h, search_url.format(INCLUDES, PAGE) + "&_offset={}".format(offset))
        total = page.get("total", 0)
        results.extend(page.get("results", []))
        offset += PAGE
        h.pump(50)
    return results


def short(md):
    title = md.get("title") or md.get("name")
    return {"_id": md.get("_id"), "type": md.get("type"), "title": title}


def classify(results):
    found = {
        "legal_no_restriction": [], "lim_null_description": [], "contact_no_role": [],
        "vector_with_attributes": [], "types": {}, "samples": {},
    }
    for md in results:
        found["types"][md.get("type")] = found["types"].get(md.get("type"), 0) + 1
        samples = found["samples"].setdefault(md.get("type"), [])
        if len(samples) < SAMPLES_PER_TYPE:
            samples.append(short(md))
        lims = md.get("limitations") or []
        if any(lim.get("type") == "legal" and not lim.get("restriction") for lim in lims):
            found["legal_no_restriction"].append(short(md))
        if any(lim.get("description") is None for lim in lims):
            found["lim_null_description"].append(short(md))
        if any(not c.get("role") for c in md.get("contacts") or []):
            found["contact_no_role"].append(short(md))
        attributes = md.get("feature-attributes") or []
        if md.get("type") == "vectorDataset" and attributes:
            aliases = sum(1 for a in attributes if a.get("alias"))
            entry = dict(short(md), n=len(attributes), aliases=aliases)
            found["vector_with_attributes"].append(entry)
    return found


def service_urls(results):
    urls = {}
    for md in results:
        if md.get("type") == "service" and md.get("path"):
            urls.setdefault(md["path"], {"format": md.get("format"), **short(md)})
        for lyr in md.get("serviceLayers") or []:
            srv = lyr.get("service") or {}
            if srv.get("path"):
                urls.setdefault(srv["path"], {"format": srv.get("format"), **short(md)})
    return {u: v for u, v in urls.items() if u.lower().startswith("https://")}


def tls_check(h, url):
    try:
        requests.get(url, timeout=10)
        req_result = "ok"
    except requests.exceptions.SSLError as exc:
        req_result = "SSLError: " + str(exc)[:200]
    except requests.RequestException as exc:
        req_result = type(exc).__name__
    reply = QgsNetworkAccessManager.instance().blockingGet(QNetworkRequest(QUrl(url)))
    qgis_error = reply.error()
    qgis_result = "ok" if qgis_error == QNetworkReply.NetworkError.NoError else enum_int(qgis_error)
    h.pump(20)
    return {"requests": req_result, "qgis": qgis_result}


def run(h):
    common.open_plugin(h)
    results = fetch_all(h)
    found = classify(results)
    found["total"] = len(results)
    services = service_urls(results)
    found["https_services"] = len(services)
    out = Path(h.out).parents[1] / "probe_latest.json"
    found["tls"] = previous_tls(out)
    if found["tls"] is None:
        found["tls"] = []
        QgsNetworkAccessManager.setTimeout(10000)  # unreachable hosts would wait 60 s each
        for url, info in list(services.items())[:MAX_SERVICES]:
            found["tls"].append(dict(info, url=url, **tls_check(h, url)))
    found["requests_ssl_fail_qgis_ok"] = [
        s for s in found["tls"] if s["requests"].startswith("SSLError") and s["qgis"] == "ok"
    ]
    out.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    h.log("probe", **{k: (len(v) if isinstance(v, list) else v) for k, v in found.items()})
    h.check("probe_done", True, file=str(out))
