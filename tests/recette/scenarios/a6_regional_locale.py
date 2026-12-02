"""A6: with a regional QGIS locale (run with --locale es_ES or fr_FR), metadata field translations
(contact roles) must use the same language as the UI, not English."""

import sys

from qgis.PyQt.QtCore import QSettings

from harness.core import PLUGIN_KEY
from scenarios import common

MAX_TRIES = 8


def run(h):
    locale = QSettings().value("locale/userLocale", "")
    lang = locale[:2] if locale[:2] in ("fr", "es") else locale
    translations = sys.modules[PLUGIN_KEY + ".modules.metadata_display"]._TRANSLATIONS
    h.log("locale", locale=locale, lang=lang)
    common.open_plugin(h)
    dlg = h.plugin.md_display.complete_md
    if common.seeded():  # the full sheet has an author besides its point of contact
        candidates = common.seed_fixtures(h, "md_full")
    else:
        candidates = common.load_probe(h)["vector_with_attributes"][:MAX_TRIES]
    for md in candidates:
        common.open_metadata(h, md["_id"])
        other_contacts = dlg.val_ct_other.text()
        if other_contacts:
            break
    h.check("metadata_with_roles_found", bool(other_contacts))
    h.log("other_contacts_text", text=other_contacts[:3000])
    if not other_contacts:
        return
    dlg.li_menu.setCurrentRow(2)  # "Contacts" page
    h.pump(300)
    h.shot("contacts_page", dlg)
    roles = translations[lang]["roles"]
    english = translations["en"]["roles"]
    shown = [k for k, label in roles.items() if label in other_contacts]
    shown_en = [k for k, label in english.items() if label in other_contacts and label != roles[k]]
    h.check("roles_in_ui_language", bool(shown) and not shown_en, ui_lang=shown, english=shown_en)
