"""Create the acceptance catalog of the plugin in Isogeo QA (content: catalog_spec.py).

Creates, or reuses when they exist: 2 workgroups, a group application, a catalog and an application
share per workgroup, the service and dataset metadata. Writes the application credentials into
RECETTE_AUTH_DIR (for the harness, never printed) and a manifest (key -> metadata UUID) into
tests/recette/_runs/seed_manifest.json.

QA only. Settings and credentials: tests/recette/seed/.env or tests/recette/.env (see .env.example),
never printed. Requires isogeo-pysdk >= 3.11 and python-dotenv (dev venv). From the repository root:
    .venv/Scripts/python.exe tests/recette/seed/seed_catalog.py                     # plan only
    .venv/Scripts/python.exe tests/recette/seed/seed_catalog.py --apply             # create
    .venv/Scripts/python.exe tests/recette/seed/seed_catalog.py --apply --recreate  # recreate
"""

import argparse
import datetime
import functools
import inspect
import json
import logging
import os
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

import catalog_spec as spec

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MANIFEST = REPO / "tests" / "recette" / "_runs" / "seed_manifest.json"
ENV_FILES = (HERE / ".env", HERE.parent / ".env")
# catalog_spec keys that drive the seeding and are not metadata fields
SPEC_ONLY_KEYS = {
    "key",
    "wg",
    "keywords",
    "inspire",
    "attributes",
    "contacts",
    "events",
    "conditions",
    "limitations",
    "layers",
    "srs",
    "bbox",
}
LICENSE_LINK = "https://www.etalab.gouv.fr/licence-ouverte-open-licence"


def tolerate_unknown_api_fields():
    """Workaround for isogeo-pysdk 3.11: its models raise TypeError on any field the API added since
    (e.g. hasAIFunctionalities on workgroups), even inside its own create() methods. Patch their
    __init__ to drop the fields they do not declare."""
    from isogeo_pysdk import models

    for cls in vars(models).values():
        if not (inspect.isclass(cls) and hasattr(cls, "ATTR_TYPES")):
            continue
        params = inspect.signature(cls.__init__).parameters
        if any(p.kind is p.VAR_KEYWORD for p in params.values()):
            continue

        def init(self, *args, _init=cls.__init__, _names=frozenset(params), **kwargs):
            _init(self, *args, **{k: v for k, v in kwargs.items() if k in _names})

        cls.__init__ = init


def find_by_name(items, name, key=lambda item: item.get("name")):
    return next((item for item in items if key(item) == name), None)


# ----- settings ---------------------------------------------------------------------------------
def load_env():
    path = next((p for p in ENV_FILES if p.is_file()), None)
    if path is None:
        sys.exit("Missing .env ({}): copy .env.example and fill it in.".format(ENV_FILES[0]))
    load_dotenv(path)


def setting(name: str, default: str = None):
    value = os.environ.get(name) or default
    if not value:
        sys.exit("Missing setting in .env: {}".format(name))
    return value


def id_url():
    return setting("ISOGEO_ID_URL").rstrip("/")


def check_qa():
    if setting("ISOGEO_PLATFORM").lower() != "qa" or ".qa." not in (
        urlparse(id_url()).hostname or ""
    ):
        sys.exit(
            "Refused: this script only runs against Isogeo QA (ISOGEO_PLATFORM / ISOGEO_ID_URL)."
        )


def database_of(dbms: str, connection_name: str):
    """Database of a connection of _user/db_connections.json (only that field is read)."""
    connections = json.loads((REPO / "_user" / "db_connections.json").read_text(encoding="utf-8"))
    conn = find_by_name(
        connections.get(dbms, []), connection_name, key=lambda c: c.get("connection_name")
    )
    if conn is None:
        sys.exit(
            "{} connection '{}' not found in _user/db_connections.json".format(
                dbms, connection_name
            )
        )
    return conn.get("database_alias") or conn.get("database")


def resolved_metadata():
    """catalog_spec.METADATA with prefixed titles and resolved placeholders."""
    values = {
        "data": setting("RECETTE_SEED_DATA_ROOT", str(HERE.parent / "data")),
        "pg_db": database_of("PostgreSQL", setting("RECETTE_SEED_POSTGIS_CONNECTION")),
        "ora_db": database_of("Oracle", setting("RECETTE_SEED_ORACLE_CONNECTION")),
    }
    out = []
    for source in spec.METADATA:
        entry = dict(source, title=spec.TITLE_PREFIX + source["title"])
        for field in ("path", "name"):
            if entry.get(field):
                entry[field] = entry[field].format(**values)
        if "{data}" in source.get("path", ""):  # file of the test data folder: native separators
            entry["path"] = str(Path(entry["path"]))
        out.append(entry)
    return out


def print_plan(metadata):
    print(
        "Workgroups : {}, {}".format(
            setting("RECETTE_SEED_WORKGROUP_1"), setting("RECETTE_SEED_WORKGROUP_2")
        )
    )
    print(
        "Application: {} (credentials -> {})".format(
            setting("RECETTE_SEED_APPLICATION"), setting("RECETTE_AUTH_DIR")
        )
    )
    print("Services   : {}".format(", ".join(s["format"] for s in spec.SERVICES)))
    print(
        "Metadata   : {} ({})".format(
            len(metadata), dict(Counter((m["wg"], m["type"]) for m in metadata))
        )
    )
    for m in metadata:
        if m.get("path"):
            name = " / " + m["name"] if m.get("name") else ""
            print("  {:22} {:9} {}{}".format(m["key"], m.get("format") or "", m["path"], name))


# ----- seeding ----------------------------------------------------------------------------------
class Seeder:
    def __init__(self, isogeo):
        self.isogeo = isogeo
        self.warnings = []
        self.workgroups = {}  # "1"/"2" -> Workgroup
        self.catalogs = {}  # "1"/"2" -> Catalog
        self.application = None
        self.keywords = {}  # (thesaurus, text) -> Keyword
        self.srs = {}  # code -> CoordinateSystem
        self.services = {}  # spec key -> service Metadata (with layers)
        self.manifest = {}  # spec key -> manifest entry

    def warn(self, message):
        self.warnings.append(message)
        print("  WARNING: " + message)

    def call(self, label, func, *args, **kwargs):
        """pysdk call whose failures (exception, or the (False, response) tuple pysdk returns on API
        errors) become warnings and None."""
        try:
            result = func(*args, **kwargs)
        except Exception as e:
            self.warn("{}: {}".format(label, e))
            return None
        if isinstance(result, tuple) or result is False:
            response = result[1] if isinstance(result, tuple) and len(result) > 1 else result
            self.warn("{}: {}".format(label, getattr(response, "text", response)))
            return None
        return result

    def record(self, key, md_id, entry):
        self.manifest[key] = {
            "_id": md_id,
            **{f: entry.get(f) for f in ("title", "type", "format", "wg")},
        }

    # workgroups, application, catalogs, shares (pysdk create(check_exists=1) returns False when the
    # object exists: lookups are done here)
    def ensure_workgroups(self):
        from isogeo_pysdk import Contact, Workgroup

        listing = self.isogeo.workgroup.listing(include=(), caching=0)
        for num in ("1", "2"):
            name = setting("RECETTE_SEED_WORKGROUP_" + num)
            existing = find_by_name(listing, name, key=lambda wg: wg["contact"]["name"])
            if existing:
                self.workgroups[num] = Workgroup(**existing)
                print("Workgroup {} reused: {}".format(num, name))
                continue
            # legacy service links: dataset <-> service layer associations (serviceLayers)
            new = Workgroup(
                contact=Contact(name=name),
                metadataLanguage="fr",
                canCreateMetadata=True,
                canCreateLegacyServiceLinks=True,
            )
            created = self.call(
                "create workgroup " + name, self.isogeo.workgroup.create, new, check_exists=0
            )
            if not created:
                sys.exit("Cannot go on without workgroup '{}'.".format(name))
            self.workgroups[num] = created
            print("Workgroup {} created: {}".format(num, name))

    def ensure_application(self):
        name = setting("RECETTE_SEED_APPLICATION")
        existing = find_by_name(self.isogeo.application.listing(include=(), caching=0), name)
        if existing:
            self.application = self.isogeo.application.get(existing["_id"], include=("groups",))
            print("Application reused: {}".format(name))
        else:
            self.application = self.create_application(name)
            print("Application created: {}".format(name))
        # the API only lets a workgroup share to an application associated with that workgroup
        groups = [(g or {}).get("_id") for g in self.application.groups or []]
        for num, wg in self.workgroups.items():
            if wg._id not in groups:
                self.call(
                    "associate application to workgroup " + num,
                    self.isogeo.application.associate_group,
                    self.application,
                    wg,
                    force=1,
                )
        self.write_credentials()

    def create_application(self, name):
        """Direct request: the pysdk Application model does not send "kind" (confidential = with a
        secret)."""
        from isogeo_pysdk import Application
        from isogeo_pysdk.checker import IsogeoChecker

        payload = {"name": name, "type": "group", "kind": "confidential", "canHaveManyGroups": True}
        response = self.isogeo.post(
            url=self.isogeo.utils.get_request_base_url(route="applications"),
            json=payload,
            headers=self.isogeo.header,
            proxies=self.isogeo.proxies,
            verify=self.isogeo.ssl,
            timeout=self.isogeo.timeout,
        )
        if isinstance(IsogeoChecker().check_api_response(response), tuple):
            sys.exit(
                "Application creation failed: {} {}".format(
                    response.status_code, response.text[:300]
                )
            )
        return Application(**response.json())

    def write_credentials(self):
        """client_secrets.json for the plugin (format read by IsogeoPlgTools.credentials_loader)."""
        target = REPO / setting("RECETTE_AUTH_DIR") / "client_secrets.json"
        if target.is_file():
            print("Credentials file kept: {}".format(target.relative_to(REPO)))
            return
        if not (self.application.client_id and self.application.client_secret):
            self.warn(
                "the API did not return the application secret: download client_secrets.json "
                "from the Isogeo app and put it into {}".format(target.parent)
            )
            return
        content = {
            "web": {
                "client_id": self.application.client_id,
                "client_secret": self.application.client_secret,
                "auth_uri": id_url() + "/oauth/authorize",
                "token_uri": id_url() + "/oauth/token",
            }
        }
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(content, indent=4), encoding="utf-8")
        print("Credentials written: {}".format(target.relative_to(REPO)))

    def ensure_catalog(self, wg, name):
        from isogeo_pysdk import Catalog

        existing = find_by_name(self.isogeo.catalog.listing(wg._id, include=(), caching=0), name)
        if existing:
            return Catalog(**existing)
        return self.call(
            "create catalog",
            self.isogeo.catalog.create,
            wg._id,
            Catalog(name=name, scan=False),
            check_exists=0,
        )

    def ensure_share(self, wg, name):
        from isogeo_pysdk import Share

        existing = find_by_name(self.isogeo.share.listing(workgroup_id=wg._id, caching=0), name)
        if existing:
            return self.isogeo.share.get(existing["_id"], include=("applications", "catalogs"))
        new = Share(name=name, type="application", rights=[])
        return self.call("create share", self.isogeo.share.create, wg._id, new, check_exists=0)

    def ensure_catalogs_and_shares(self):
        name = setting("RECETTE_SEED_APPLICATION")
        for num, wg in self.workgroups.items():
            catalog, share = self.ensure_catalog(wg, name), self.ensure_share(wg, name)
            if not (catalog and share):
                sys.exit("Cannot go on without the catalog and share of workgroup {}.".format(num))
            self.catalogs[num] = catalog
            if not find_by_name(share.catalogs or [], catalog._id, key=lambda c: c.get("_id")):
                self.call("share catalog", self.isogeo.share.associate_catalog, share, catalog)
            if not find_by_name(
                share.applications or [], self.application._id, key=lambda a: a.get("_id")
            ):
                self.call(
                    "share to application",
                    self.isogeo.share.associate_application,
                    share,
                    self.application,
                )
            print("Catalog and share ready in workgroup {}".format(num))

    # existing seeded metadata
    def seeded_metadata(self):
        """Title -> UUID of the metadata of the seed workgroups whose title has the seed prefix."""
        found = {}
        for wg in self.workgroups.values():
            search = self.isogeo.search(
                group=wg._id, whole_results=True, include=(), page_size=100, check=False
            )
            for md in search.results:
                if (md.get("title") or "").startswith(spec.TITLE_PREFIX):
                    found[md["title"]] = md["_id"]
        if MANIFEST.is_file():  # the search index lags behind recent creations
            for entry in (
                json.loads(MANIFEST.read_text(encoding="utf-8")).get("metadata", {}).values()
            ):
                if entry["title"] not in found and self.isogeo.metadata.exists(entry["_id"]):
                    found[entry["title"]] = entry["_id"]
        return found

    def delete_seeded(self, seeded):
        for title, md_id in seeded.items():
            self.call("delete " + title, self.isogeo.metadata.delete, md_id)
        print("{} seeded metadata deleted".format(len(seeded)))
        seeded.clear()

    # keywords
    @functools.cached_property
    def inspire_thesaurus_id(self):
        thesauri = self.isogeo.thesaurus.thesauri(caching=0)
        return next((t["_id"] for t in thesauri if "inspire" in (t.get("code") or "")), None)

    def keyword(self, text, thesaurus_id=None):
        from isogeo_pysdk import Keyword

        key = (thesaurus_id, text)
        if key not in self.keywords:
            # INSPIRE themes: existing keywords only (create() only allows 2 thesauri)
            if thesaurus_id:
                search = self.isogeo.keyword.thesaurus(
                    thesaurus_id=thesaurus_id, query=text, include=()
                )
                match = find_by_name(search.results, text, key=lambda kw: kw.get("text"))
                self.keywords[key] = Keyword(**match) if match else None
            else:
                self.keywords[key] = self.call(
                    "keyword " + text,
                    self.isogeo.keyword.create,
                    Keyword(text=text),
                    check_exists=1,
                )
        return self.keywords[key]

    def tag(self, md, entry):
        texts = [(t, None) for t in [setting("RECETTE_SEED_MARKER")] + entry.get("keywords", [])]
        texts += [(t, self.inspire_thesaurus_id) for t in entry.get("inspire", [])]
        for text, thesaurus_id in texts:
            kw = self.keyword(text, thesaurus_id)
            if kw is None:
                self.warn("keyword not found: " + text)
            else:
                self.call("tag " + text, self.isogeo.keyword.tagging, md, kw)

    # services
    def ensure_services(self, seeded):
        wg = self.workgroups["1"]
        for srv in spec.SERVICES:
            title = spec.TITLE_PREFIX + srv["title"]
            if title in seeded:
                md = self.isogeo.metadata.get(seeded[title], include=("layers",))
            else:
                md = self.create_service(wg, srv, title)
                if md is None:
                    continue
            if not md.layers or md.title != title:
                md = self.autofill_service(md._id, title)
            self.services[srv["key"]] = md
            self.record(srv["key"], md._id, dict(srv, title=title, type="service", wg="1"))
            print("Service {:14} {} layer(s)".format(srv["key"], len(md.layers or [])))

    def create_service(self, wg, srv, title):
        md = self.call(
            "create service " + title,
            self.isogeo.services.create,
            workgroup_id=wg._id,
            service_url=srv["url"],
            service_type=srv["type"],
            service_format=srv["format"],
            service_title=title,
            check_exists=0,
        )
        if md is None:
            return None
        self.tag(md, {})
        self.call(
            "catalog " + title, self.isogeo.catalog.associate_metadata, md, self.catalogs["1"]
        )
        return md

    def autofill_service(self, md_id, title):
        """Fill the service layers from its GetCapabilities and set its title: the API does it on a
        PATCH only, while pysdk update() (also used by services.create) forces PUT for services."""
        url = self.isogeo.utils.get_request_base_url(route="resources/{}".format(md_id))
        response = self.isogeo.patch(
            url=url,
            json={"title": title},
            headers=self.isogeo.header,
            proxies=self.isogeo.proxies,
            verify=self.isogeo.ssl,
            timeout=self.isogeo.timeout,
        )
        if not response.ok:
            self.warn("autofill {}: {} {}".format(title, response.status_code, response.text[:200]))
        return self.isogeo.metadata.get(md_id, include=("layers",))

    def service_layer(self, link):
        from isogeo_pysdk import ServiceLayer

        service = self.services.get(link["service"])
        if service is None:
            return None, None
        if link["layer"]:
            # OGC layer ids may carry a namespace: "{http://.../geoserver/test}dtng_with_aliases"
            layer = find_by_name(
                service.layers or [],
                link["layer"],
                key=lambda ly: (ly.get("id") or "").split("}")[-1],
            )
        else:
            layer = next((ly for ly in service.layers or [] if ly.get("type") != "table"), None)
        if layer is None:
            self.warn(
                "no layer '{}' in service {}".format(link["layer"] or "usable", link["service"])
            )
            return service, None
        return service, ServiceLayer(**layer)

    # metadata
    def create_metadata(self, entry):
        from isogeo_pysdk import Metadata

        fields = {k: v for k, v in entry.items() if k not in SPEC_ONLY_KEYS and v is not None}
        if entry.get("bbox"):
            x0, y0, x1, y1 = entry["bbox"]
            fields["envelope"] = {
                "type": "Polygon",
                "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]],
            }
        wg = self.workgroups[entry["wg"]]
        md = self.call(
            "create " + entry["title"], self.isogeo.metadata.create, wg._id, Metadata(**fields)
        )
        if md is None:
            return None
        self.tag(md, entry)
        self.add_srs(md, entry)
        self.add_subresources(md, entry, wg)
        for link in entry.get("layers", []):
            service, layer = self.service_layer(link)
            if layer is not None:
                self.call(
                    "link layer " + str(layer.name),
                    self.isogeo.metadata.layers.associate_metadata,
                    service,
                    layer,
                    md,
                )
        self.call(
            "catalog " + entry["title"],
            self.isogeo.catalog.associate_metadata,
            md,
            self.catalogs[entry["wg"]],
        )
        return md

    def add_srs(self, md, entry):
        code = entry.get("srs")
        if not code:
            return
        if code not in self.srs:
            self.srs[code] = self.call("srs " + code, self.isogeo.srs.get, code)
        if self.srs[code] is not None:
            self.call("associate srs", self.isogeo.srs.associate_metadata, md, self.srs[code])

    def add_subresources(self, md, entry, wg):
        from isogeo_pysdk import Condition, Contact, Event, FeatureAttribute, Limitation

        for attr in entry.get("attributes", []):
            self.call(
                "attribute " + attr["name"],
                self.isogeo.metadata.attributes.create,
                md,
                FeatureAttribute(**attr),
            )
        for event in entry.get("events", []):
            self.call(
                "event " + event["kind"], self.isogeo.metadata.events.create, md, Event(**event)
            )
        for lim in entry.get("limitations", []):
            self.call("limitation", self.isogeo.metadata.limitations.create, md, Limitation(**lim))
        for contact in entry.get("contacts", []):
            fields = {k: v for k, v in contact.items() if k != "role"}
            # pysdk caches contact names for one workgroup only: contacts are seeded in workgroup 1
            # only
            created = self.call(
                "contact", self.isogeo.contact.create, wg._id, Contact(**fields), check_exists=1
            )
            if created:
                self.call(
                    "associate contact",
                    self.isogeo.contact.associate_metadata,
                    md,
                    created,
                    contact["role"],
                )
        for cond in entry.get("conditions", []):
            lic = self.license(wg, cond["license"]) if cond["license"] else None
            self.call(
                "condition",
                self.isogeo.metadata.conditions.create,
                md,
                Condition(description=cond["description"], license=lic),
            )

    def license(self, wg, name):
        from isogeo_pysdk import License

        existing = find_by_name(self.isogeo.license.listing(wg._id, include=(), caching=0), name)
        if existing:
            return License(**existing)
        new = License(name=name, link=LICENSE_LINK, content="Licence de recette.")
        return self.call("license", self.isogeo.license.create, wg._id, check_exists=0, license=new)

    def ensure_metadata(self, entries, seeded):
        new = 0
        for entry in entries:
            md_id = seeded.get(entry["title"])
            if md_id is None:
                md = self.create_metadata(entry)
                if md is None:
                    continue
                md_id, new = md._id, new + 1
                print("  + {}".format(entry["title"]))
            self.record(entry["key"], md_id, entry)
        print("Metadata: {} created, {} reused".format(new, len(entries) - new))

    def write_manifest(self):
        manifest = {
            "generated": datetime.datetime.now().isoformat(timespec="seconds"),
            "workgroups": {
                num: {"_id": wg._id, "name": setting("RECETTE_SEED_WORKGROUP_" + num)}
                for num, wg in self.workgroups.items()
            },
            "application": {"_id": self.application._id, "name": self.application.name},
            "metadata": self.manifest,
            "warnings": self.warnings,
        }
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        print("Manifest: {} ({} warnings)".format(MANIFEST.relative_to(REPO), len(self.warnings)))


def connect():
    from isogeo_pysdk import Isogeo

    tolerate_unknown_api_fields()
    isogeo = Isogeo(
        auth_mode="user_legacy",
        client_id=setting("ISOGEO_API_USER_LEGACY_CLIENT_ID"),
        client_secret=setting("ISOGEO_API_USER_LEGACY_CLIENT_SECRET"),
        auto_refresh_url=id_url() + "/oauth/token",
        platform="qa",
        lang="fr",
    )
    isogeo.connect(username=setting("ISOGEO_USER_NAME"), password=setting("ISOGEO_USER_PASSWORD"))
    return isogeo


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--apply", action="store_true", help="call the API (otherwise: plan only)")
    parser.add_argument("--recreate", action="store_true", help="delete the seeded metadata first")
    args = parser.parse_args()
    load_env()
    check_qa()
    entries = resolved_metadata()
    print_plan(entries)
    if not args.apply:
        print("\nPlan only: nothing sent to the API. Run again with --apply.")
        return
    logging.basicConfig(level=logging.WARNING)
    seeder = Seeder(connect())
    seeder.ensure_workgroups()
    seeder.ensure_application()
    seeder.ensure_catalogs_and_shares()
    seeded = seeder.seeded_metadata()
    if args.recreate:
        seeder.delete_seeded(seeded)
    seeder.ensure_services(seeded)
    seeder.ensure_metadata(entries, seeded)
    seeder.write_manifest()


if __name__ == "__main__":
    main()
