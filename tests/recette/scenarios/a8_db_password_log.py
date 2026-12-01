"""A8: a database connection that fails must not write its password in clear in the plugin logs.

Run with RECETTE_BOGUS_DB=1: the test copy of db_connections.json gets an unreachable clone of the
first PostgreSQL connection with a dummy password (run_recette.BOGUS_DB_PASSWORD), tried as soon as
a PostGIS metadata is displayed in the results.
"""

from pathlib import Path

from qgis.core import QgsApplication

from harness.core import PLUGIN_KEY
from run_recette import BOGUS_DB_NAME, BOGUS_DB_PASSWORD_MARK
from scenarios import common


def run(h):
    common.open_plugin(h)
    common.ensure_results_shown(h)
    h.pump(3000)
    plugin_dir = Path(QgsApplication.qgisSettingsDirPath()) / "python" / "plugins" / PLUGIN_KEY
    logs = {
        "production log (_logs)": plugin_dir / "_logs" / "log_isogeo_plugin.log",
        "harness debug log": Path(h.out) / "plugin_debug.log",
    }
    texts = {
        label: path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        for label, path in logs.items()
    }
    # connections are loaded at plugin start, before the harness hooks the logger: production log
    h.check("bogus_connection_tried", BOGUS_DB_NAME in texts["harness debug log"])
    invalid_msg = "Invalid PostgreSQL connection"
    h.check("incomplete_connection_rejected", invalid_msg in texts["production log (_logs)"])
    for label, text in texts.items():
        leaks = [line for line in text.splitlines() if BOGUS_DB_PASSWORD_MARK in line]
        key = label.split()[0]
        invalid = [line[:200] for line in leaks if invalid_msg in line]
        failed = [line[:200] for line in leaks if invalid_msg not in line]
        h.check("password_absent_from_{}_connection_failure".format(key), not failed, lines=failed)
        h.check("password_absent_from_{}_invalid_entry".format(key), not invalid, lines=invalid)
