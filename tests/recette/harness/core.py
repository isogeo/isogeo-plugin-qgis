"""Runtime harness driving the Isogeo plugin inside a real QGIS session.

Started by entry.py (QGIS "--code" option). Configuration comes from env vars set by run_recette.py:
RECETTE_HOME (this package's parent), RECETTE_SCENARIO (module name in scenarios/), RECETTE_OUT
(output directory), RECETTE_PLUGIN (plugin folder name, default "isogeo_search_engine").

Everything observable is recorded as timestamped events in report.json: plugin API requests and
signals, Python exceptions, QGIS log and message bar messages, dialogs (modal ones are answered
automatically, see Harness.answer_next), widget state snapshots and screenshots.
"""

import importlib
import json
import logging
import os
import sys
import time
import traceback
from pathlib import Path

from qgis.core import Qgis, QgsApplication, QgsProject
from qgis.PyQt.QtCore import QEventLoop, QTimer
from qgis.PyQt.QtWidgets import QApplication, QDialog, QMessageBox
from qgis.utils import iface, plugin_times, plugins

PLUGIN_KEY = os.environ.get("RECETTE_PLUGIN", "isogeo_search_engine")
COMBOS = (
    "cbb_type", "cbb_format", "cbb_owner", "cbb_inspire", "cbb_grpTh", "cbb_srs", "cbb_contact",
    "cbb_license", "cbb_geofilter", "cbb_geo_op", "cbb_ob", "cbb_od", "cbb_quicksearch_use",
)
PLUGIN_ATTRS = (
    "savedSearch", "hardReset", "showResult", "page_index", "results_count", "_last_search_url",
    "_repopulate", "pluginIsActive",
)
MAX_QGIS_LOG_EVENTS = 1500
BLOCKING_DIALOGS = ("QgsAuthSslErrorsDialog", "QgsCredentialDialog")  # QGIS prompts run with exec()


def enum_int(value):
    """Integer value of a Qt/QGIS enum: PyQt6 (QGIS 4) enums are not int subclasses."""
    return int(getattr(value, "value", value))


class Harness:
    def __init__(self, scenario: str, out_dir: Path):
        self.scenario = scenario
        self.out = out_dir
        self.out.mkdir(parents=True, exist_ok=True)
        self.t0 = time.time()
        self.events = []
        self.checks = []
        self.shot_index = 0
        self.qgis_log_count = 0
        self.signal_counts = {"search": 0, "details": 0, "shares": 0, "api": 0}
        self.visible_windows = set()
        self.answers = []
        self.finished = False
        self.perf = None
        self._watcher = QTimer()
        self._watcher.setInterval(200)
        self._watcher.timeout.connect(self._watch_windows)
        self._autosave = QTimer()  # keeps a report even if QGIS hangs and gets killed
        self._autosave.setInterval(10000)
        self._autosave.timeout.connect(self.write_report)

    # -- recording -------------------------------------------------------------------------------
    def log(self, kind: str, **data):
        self.events.append({"t": round(time.time() - self.t0, 3), "kind": kind, **data})

    def check(self, name: str, ok: bool, **details):
        """Record an expectation; a failed check on the current code means a reproduced bug."""
        self.checks.append({"name": name, "ok": bool(ok), **details})
        self.log("check", name=name, ok=bool(ok), **details)
        return ok

    def shot(self, name: str, widget=None):
        widget = widget or iface.mainWindow()
        self.shot_index += 1
        path = self.out / "{:02d}_{}.png".format(self.shot_index, name)
        try:
            widget.grab().save(str(path))
            self.log("screenshot", file=path.name)
        except RuntimeError as exc:  # C++ object already deleted
            self.log("screenshot_failed", name=name, error=str(exc))

    def write_report(self):
        report = {
            "scenario": self.scenario,
            "plugin_key": PLUGIN_KEY,
            "plugin_version": self._plugin_version(),
            "qgis_version": Qgis.QGIS_VERSION,
            "checks": self.checks,
            "events": self.events,
        }
        with open(self.out / "report.json", "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1, default=str)

    def _plugin_version(self):
        meta = Path(QgsApplication.qgisSettingsDirPath()) / "python" / "plugins" / PLUGIN_KEY
        try:
            for line in (meta / "metadata.txt").read_text(encoding="utf-8").splitlines():
                if line.startswith("version="):
                    return line.split("=", 1)[1].strip()
        except OSError:
            pass
        return None

    # -- event loop helpers ------------------------------------------------------------------------
    def pump(self, ms: int = 300):
        end = time.time() + ms / 1000
        while time.time() < end:
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            time.sleep(0.01)

    def wait_until(self, predicate, timeout: float = 30, label: str = ""):
        start = time.time()
        while time.time() - start < timeout:
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            if predicate():
                self.log("wait_ok", label=label, waited=round(time.time() - start, 2))
                return True
            time.sleep(0.02)
        self.log("wait_timeout", label=label, timeout=timeout)
        return False

    def wait_signal(self, key: str, since: int, timeout: float = 30):
        """Wait until the plugin's ApiRequester emitted `key` more than `since` times."""
        return self.wait_until(lambda: self.signal_counts[key] > since, timeout, "signal " + key)

    def settle(self, quiet_ms: int = 1500, timeout: float = 30):
        """Wait until no API request has been sent nor answered for quiet_ms."""
        last = [len(self.events)]
        stamp = [time.time()]

        def quiet():
            n = sum(1 for e in self.events if e["kind"] in ("api_send", "api_signal"))
            if n != last[0]:
                last[0], stamp[0] = n, time.time()
            return time.time() - stamp[0] > quiet_ms / 1000

        last[0] = sum(1 for e in self.events if e["kind"] in ("api_send", "api_signal"))
        return self.wait_until(quiet, timeout, "settle")

    # -- plugin access and UI actions -------------------------------------------------------------
    @property
    def plugin(self):
        return plugins.get(PLUGIN_KEY)

    @property
    def form(self):
        return getattr(self.plugin, "form_mng", None)

    def click(self, widget, label: str = None):
        name = label or widget.objectName()
        enabled, visible = widget.isEnabled(), widget.isVisible()
        self.log("click", widget=name, enabled=enabled, visible=visible)
        if not (enabled and visible):
            return False
        widget.click()
        return True

    def choose(self, cbb, index: int = None, text: str = None, data=None):
        """Select a combobox item and emit `activated` like a user selection does."""
        if index is None:
            index = cbb.findText(text) if text is not None else cbb.findData(data)
        self.log(
            "choose", widget=cbb.objectName(), index=index, enabled=cbb.isEnabled(),
            item=cbb.itemText(index) if index >= 0 else None,
        )
        if index < 0 or not cbb.isEnabled():
            return False
        cbb.setCurrentIndex(index)
        cbb.activated.emit(index)
        return True

    def start_perf(self):
        """Start the performance instruments (harness/perf.py); results go to perf.json."""
        from harness.perf import Perf

        self.perf = Perf()
        self.perf.start()
        self.log("perf_start", plugin_times={k: str(v) for k, v in plugin_times.items()})

    def timed(self, label: str):
        """Context manager timing a scenario step (requires start_perf)."""
        return self.perf.timed(label)

    def write_perf(self):
        from harness.perf import api_timings

        self.perf.stop()
        report = dict(self.perf.report(), api=api_timings(self.events))
        with open(self.out / "perf.json", "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)

    def answer_next(self, answer):
        """Queue the answer to the next modal dialog: a QMessageBox.StandardButton, "accept" or
        "reject". Without queued answer, a message box is rejected (escape button) and other modal
        dialogs are left open."""
        self.answers.append(answer)

    # -- observation -------------------------------------------------------------------------------
    def state(self, label: str):
        """Snapshot of the plugin and dock widgets, recorded as a "state" event and returned."""
        snap = {"plugin": self._plugin_state(), "form": self._form_state(), "project": _project()}
        self.log("state", label=label, **snap)
        return snap

    def _plugin_state(self):
        p = self.plugin
        if p is None:
            return None
        st = {a: getattr(p, a, "<n/a>") for a in PLUGIN_ATTRS}
        st["api_current_url"] = getattr(getattr(p, "api_requester", None), "currentUrl", None)
        return st

    def _form_state(self):
        f = self.form
        if f is None:
            return None
        try:
            st = {
                "visible": f.isVisible(), "tab_search_enabled": f.tab_search.isEnabled(),
                "txt_input": {"text": f.txt_input.text(), "read_only": f.txt_input.isReadOnly()},
                "combos": {n: _combo_state(getattr(f, n)) for n in COMBOS if hasattr(f, n)},
                "keywords": {
                    "count": f.cbb_chck_kw.count(), "checked": list(f.cbb_chck_kw.checkedItems()),
                },
                "lbl_page": f.lbl_page.text(), "btn_next_enabled": f.btn_next.isEnabled(),
                "btn_previous_enabled": f.btn_previous.isEnabled(),
                "results": _table_state(f.tbl_result),
            }
        except RuntimeError as exc:  # dock deleted on the C++ side
            return {"error": str(exc)}
        for name in ("chk_auto_show", "btn_show"):  # 4.0.0 checkbox / 3.7.1 button
            w = getattr(f, name, None)
            if w is not None:
                st[name] = {
                    "text": w.text(), "enabled": w.isEnabled(),
                    "checked": w.isChecked() if w.isCheckable() else None,
                }
        return st

    def _watch_windows(self):
        modal = QApplication.activeModalWidget()
        current = set()
        for w in QApplication.topLevelWidgets():
            if not isinstance(w, QDialog) or not w.isVisible():
                continue
            current.add(id(w))
            if id(w) not in self.visible_windows:
                self.log("window_opened", modal=w is modal, **_describe(w))
                self.shot("window_" + w.metaObject().className(), w)
            # Plugin windows such as the metadata sheet are modal but shown with show(): only
            # blocking prompts are answered unless the scenario queued an answer.
            blocking = isinstance(w, QMessageBox) or w.metaObject().className() in BLOCKING_DIALOGS
            if w is modal and (blocking or self.answers):
                self._answer(w)
        self.visible_windows = current

    def _answer(self, w):
        answer = self.answers.pop(0) if self.answers else "reject"
        self.log("window_answered", title=w.windowTitle(), answer=str(answer))
        if isinstance(w, QMessageBox) and not isinstance(answer, str):
            btn = w.button(answer)
            if btn is not None:
                btn.click()
                return
        if answer == "accept":
            w.accept()
        elif isinstance(w, QMessageBox) and w.escapeButton() is not None:
            w.escapeButton().click()
        else:
            w.reject()

    # -- hooks ----------------------------------------------------------------------------------
    def install(self):
        self._hook_exceptions()
        self._hook_logging()
        self._hook_qgis_messages()
        self._watcher.start()
        self._autosave.start()
        QgsApplication.instance().aboutToQuit.connect(self._on_quit)

    def _hook_exceptions(self):
        previous = sys.excepthook

        def hook(etype, value, tb):
            self.log(
                "exception", type=etype.__name__, message=str(value),
                traceback="".join(traceback.format_exception(etype, value, tb)),
            )
            previous(etype, value, tb)

        sys.excepthook = hook

    def _hook_logging(self):
        """Plugin logs at DEBUG level into plugin_debug.log; WARNING and above also become
        events."""
        harness = self

        class EventHandler(logging.Handler):
            def emit(self, record):
                message = record.getMessage()[:2000]
                harness.log("plugin_log", level=record.levelname, message=message)

        file_handler = logging.FileHandler(self.out / "plugin_debug.log", encoding="utf-8")
        log_format = "%(asctime)s %(levelname)s %(module)s.%(funcName)s:%(lineno)d %(message)s"
        file_handler.setFormatter(logging.Formatter(log_format))
        event_handler = EventHandler(level=logging.WARNING)
        parent = logging.getLogger("IsogeoQgisPlugin")  # 3.7.1 logger, parent of the 4.0.0 one
        parent.addHandler(file_handler)
        parent.addHandler(event_handler)
        for name in ("IsogeoQgisPlugin", "IsogeoQgisPlugin." + PLUGIN_KEY):
            logging.getLogger(name).setLevel(logging.DEBUG)

    def _hook_qgis_messages(self):
        def on_log(message, tag, level):
            if self.qgis_log_count < MAX_QGIS_LOG_EVENTS:
                self.qgis_log_count += 1
                self.log("qgis_log", tag=tag, level=enum_int(level), message=message[:2000])

        def on_bar(_widget):
            item = iface.messageBar().currentItem()  # widgetAdded only passes a plain QWidget
            if item is not None:
                level = enum_int(item.level())
                self.log("message_bar", title=item.title(), text=item.text(), level=level)

        QgsApplication.messageLog().messageReceived.connect(on_log)
        iface.messageBar().widgetAdded.connect(on_bar)

    def instrument_plugin(self):
        """Wrap ApiRequester.send_request and count its signals (slots connected after the plugin's
        ones, so a count increment means the plugin slot has run)."""
        req = self.plugin.api_requester
        original = req.send_request

        def send_request(request_type="search", *args, **kwargs):
            url = req.currentUrl if request_type in ("search", "details") else None
            self.log("api_send", request_type=request_type, url=url)
            return original(request_type, *args, **kwargs)

        req.send_request = send_request
        original_handle = req.handle_reply

        def handle_reply(reply, *args, **kwargs):  # bound by send_request at each request
            self.log("api_reply", url=reply.url().toString()[:200], error=enum_int(reply.error()))
            return original_handle(reply, *args, **kwargs)

        req.handle_reply = handle_reply
        for key in self.signal_counts:
            getattr(req, key + "_sig").connect(self._counter(key))

    def _counter(self, key):
        def slot(*args):
            self.signal_counts[key] += 1
            extra = {"value": args[0]} if key == "api" else {}
            if key == "search" and args and isinstance(args[0], dict):
                extra = {"total": args[0].get("total")}
            if key == "details" and args and isinstance(args[0], dict):
                md = args[0]
                attributes = md.get("feature-attributes") or []
                extra = {"_id": md.get("_id"), "type": md.get("type")}
                extra["attributes"] = len(attributes)
            self.log("api_signal", signal=key, **extra)

        return slot

    def _on_quit(self):
        self.log("qgis_about_to_quit")
        self.write_report()

    # -- lifecycle --------------------------------------------------------------------------------
    def run(self):
        self.install()
        self.log("harness_start", scenario=self.scenario)
        try:
            if not self.wait_until(lambda: self.plugin is not None, 60, "plugin loaded"):
                self.check("plugin_loaded", False, loaded=sorted(plugins))
                return
            self.instrument_plugin()
            module = importlib.import_module("scenarios." + self.scenario)
            module.run(self)
        except Exception:
            self.log("harness_error", traceback=traceback.format_exc())
        finally:
            self.finish()

    def finish(self):
        if self.finished:
            return
        self.finished = True
        self.log("harness_finish")
        if self.perf is not None:
            self.write_perf()
        self.write_report()
        QTimer.singleShot(300, _quit_qgis)


# -- module helpers ------------------------------------------------------------------------------
def _combo_state(cbb):
    return {"count": cbb.count(), "current": cbb.currentText(), "enabled": cbb.isEnabled()}


def _table_state(tbl):
    rows = []
    for r in range(tbl.rowCount()):
        title = tbl.cellWidget(r, 0)
        action = tbl.cellWidget(r, 3)
        rows.append({
            "title": title.text() if title is not None else None,
            "action": type(action).__name__ if action is not None else None,
        })
    return {"enabled": tbl.isEnabled(), "row_count": tbl.rowCount(), "rows": rows}


def _project():
    prj = QgsProject.instance()
    canvas = iface.mapCanvas()
    e = canvas.extent()
    return {
        "crs": prj.crs().authid(),
        "extent": [round(v, 3) for v in (e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum())],
        "layers": [
            {"name": lyr.name(), "provider": lyr.providerType(), "valid": lyr.isValid()}
            for lyr in prj.mapLayers().values()
        ],
    }


def _describe(w):
    info = {"class": w.metaObject().className(), "title": w.windowTitle()}
    if isinstance(w, QMessageBox):
        info.update(text=w.text(), informative=w.informativeText())
    return info


def _quit_qgis():
    # Pending tasks (e.g. font download of a new profile) would open a blocking "Active tasks"
    # prompt
    QgsApplication.taskManager().cancelAll()
    prj = QgsProject.instance()
    prj.clear()
    prj.setDirty(False)
    iface.actionExit().trigger()


_HARNESS = None


def start():
    """Entry point called from entry.py: run the scenario once QGIS finished starting."""
    global _HARNESS
    out = Path(os.environ["RECETTE_OUT"])
    _HARNESS = Harness(os.environ["RECETTE_SCENARIO"], out)
    QTimer.singleShot(3000, _HARNESS.run)
