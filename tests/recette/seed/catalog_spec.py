"""Content of the acceptance catalog: what the seed script creates in Isogeo QA.

Each entry has a stable `key` (scenarios find it through the seed manifest) and a unique title. `wg`
"1" or "2" refers to RECETTE_SEED_WORKGROUP_1 / _2. Placeholders resolved by the seed script:
- {data}: folder of the test files (RECETTE_SEED_DATA_ROOT, default tests/recette/data)
- {pg_db} / {ora_db}: database of the PostGIS / Oracle connection named in .env
"""

TITLE_PREFIX = "Recette QGIS - "

# Bounding boxes in WGS84 (lon/lat), sent as GeoJSON envelopes
PARIS = (2.22, 48.81, 2.47, 48.91)
ILE_DE_FRANCE = (1.44, 48.12, 3.56, 49.24)

QGIS_SERVER = "https://carto.isogeo.net/qgisserver-test"
TORONTO_WMTS = (
    "https://sampleserver6.arcgisonline.com/arcgis/rest/services/Toronto/ImageServer/WMTS"
)
ARCGIS_SERVER = "https://carto.isogeo.net/server/rest/services/isogeo_test/TEST_SAMPLE"


def service(key, title, url, fmt, kind):
    return {"key": key, "title": title, "url": url, "format": fmt, "type": kind}


def md(key, title, md_type="vectorDataset", wg="1", **fields):
    return dict(key=key, title=title, type=md_type, wg=wg, **fields)


def pg(key, title, table, md_type="vectorDataset", **fields):
    """PostGIS table: "PostgreSQL - <connection>" add option."""
    return md(
        key,
        title,
        md_type,
        format="postgis",
        path="{pg_db}",
        name=table,
        keywords=["base"],
        **fields,
    )


def ora(key, title, table, md_type="vectorDataset", **fields):
    """Oracle table: "Oracle - <connection>" add option."""
    return md(
        key,
        title,
        md_type,
        format="oracle",
        path="{ora_db}",
        name=table,
        keywords=["base"],
        **fields,
    )


def served(key, title, *service_keys, md_type="vectorDataset", layer=None, bbox=ILE_DE_FRANCE):
    """Dataset published by services: one add option per linked layer (layer None = first
    usable)."""
    links = [{"service": s, "layer": layer} for s in service_keys]
    return md(key, title, md_type, bbox=bbox, layers=links, keywords=["service"])


# Services, created with the API helper that fills their layers from the GetCapabilities
SERVICES = [
    service("srv_wms", "Service WMS QGIS Server", QGIS_SERVER, "wms", "ogc"),
    service("srv_wfs", "Service WFS QGIS Server", QGIS_SERVER, "wfs", "ogc"),
    # the WMTS of QGIS_SERVER publishes no layer
    service("srv_wmts", "Service WMTS ArcGIS (Toronto)", TORONTO_WMTS, "wmts", "ogc"),
    service(
        "srv_wfs_nogeo",
        "Service WFS GeoServer",
        "https://carto.isogeo.net/geoserver/ows",
        "wfs",
        "ogc",
    ),
    service("srv_efs", "Service EFS ArcGIS", ARCGIS_SERVER + "/FeatureServer", "efs", "esri"),
    service("srv_ems", "Service EMS ArcGIS", ARCGIS_SERVER + "/MapServer", "ems", "esri"),
]

SHP_FILE = dict(
    format="shp", path="{data}/communes_fictives.shp", geometry="Polygon", srs="2154", bbox=PARIS
)

# Feature attributes of the full sheet (A3: alias column resize, long names, missing aliases)
ATTRIBUTES = [
    {"name": "id", "alias": "Identifiant", "dataType": "integer"},
    {"name": "code_insee", "alias": "Code INSEE", "dataType": "string(5)"},
    {
        "name": "nom_commune_officiel_en_toutes_lettres",
        "alias": "Nom officiel de la commune",
        "dataType": "string(254)",
        "description": "Nom long pour tester le redimensionnement des colonnes",
    },
    {"name": "population", "alias": "Population municipale", "dataType": "integer"},
    {"name": "superficie_km2", "alias": "Superficie (km²)", "dataType": "double"},
    {"name": "date_maj", "alias": "Date de mise à jour", "dataType": "date"},
    {"name": "statut", "alias": "", "dataType": "string(20)", "description": "Alias vide"},
    {"name": "geom", "alias": "Géométrie", "dataType": "geometry"},
    {"name": "commentaire", "dataType": "string(1000)", "description": "Sans alias"},
    {"name": "x_l93", "alias": "X Lambert 93", "dataType": "double"},
    {"name": "y_l93", "alias": "Y Lambert 93", "dataType": "double"},
    {"name": "source", "alias": "Source de la donnée", "dataType": "string(50)"},
]

FULL_SHEET = dict(
    SHP_FILE,
    abstract=(
        "Fiche **complète** de recette : tous les champs sont renseignés.\n\n"
        "- caractères accentués : é è à ç ô œ « guillemets »\n"
        "- caractères spéciaux : & < > ' \"\n\n"
        "Lien : https://www.isogeo.com"
    ),
    features=3,
    scale=25000,
    updateFrequency="P1Y",
    collectionContext="Contexte de collecte de recette.",
    collectionMethod="Méthode de collecte de recette.",
    validFrom="2024-01-01",
    validTo="2030-12-31",
    validityComment="Validité de recette.",
    keywords=["commune", "accès piétons", "voirie"],
    inspire=["Unités administratives"],
    attributes=ATTRIBUTES,
    contacts=[
        {"name": "Recette - Contact", "email": "contact@recette.invalid", "role": "pointOfContact"},
        {"name": "Recette - Auteur", "organization": "Isogeo", "role": "author"},
    ],
    events=[
        {"kind": "creation", "date": "2024-01-15"},
        {"kind": "update", "date": "2025-06-30", "description": "Mise à jour de recette"},
        {"kind": "publication", "date": "2025-07-01", "description": "Publication de recette"},
    ],
    conditions=[
        {"license": "Licence Ouverte - Recette", "description": "Condition avec licence"},
        {"license": None, "description": "Condition sans licence"},
    ],
    # S3: a limitation without description
    limitations=[
        {"type": "legal", "restriction": "license", "description": "Limitation légale décrite"},
        {"type": "legal", "restriction": "other", "description": None},
        {"type": "security", "description": "Limitation de sécurité"},
    ],
)

METADATA = [
    # files: "Data file" add option
    md(
        "file_geojson",
        "Fichier GeoJSON - points d'intérêt",
        format="geojson",
        path="{data}/points_interet.geojson",
        geometry="Point",
        srs="4326",
        bbox=PARIS,
        keywords=["fichier"],
    ),
    md("file_shp", "Fichier SHP - communes fictives", **SHP_FILE, keywords=["fichier", "commune"]),
    md(
        "file_geotiff",
        "Fichier GeoTIFF - altitude fictive",
        "rasterDataset",
        format="geotiff",
        path="{data}/altitude_fictive.tif",
        srs="2154",
        bbox=PARIS,
        keywords=["fichier"],
    ),
    md(
        "file_missing",
        "Fichier absent du disque",
        format="geojson",
        path="{data}/absent/inexistant.geojson",
        keywords=["fichier"],
    ),
    md(
        "file_unreachable_unc",
        "Fichier sur un partage réseau injoignable",
        format="shp",
        path=r"\\recette-serveur-inexistant\partage\donnee.shp",
        keywords=["fichier"],
    ),
    # databases
    pg(
        "pg_vector", "PostGIS - stations Vélib", "demo.stations_velib", geometry="Point", bbox=PARIS
    ),
    pg("pg_empty", "PostGIS - table vide", "demo.table_vide"),
    pg("pg_nogeo", "PostGIS - table sans géométrie", "demo.que_faire_en_RI", "noGeoDataset"),
    ora(
        "ora_vector",
        "Oracle - kiosques de presse",
        "ISOGEO_DEMO_SPATIAL.KIOSQUES_DE_PRESSE",
        geometry="Point",
        bbox=PARIS,
    ),
    ora(
        "ora_view",
        "Oracle - vue départements d'Île-de-France",
        "ISOGEO_TEST_SPATIAL.V_DEPARTEMENT_IDF",
        geometry="Polygon",
        bbox=ILE_DE_FRANCE,
    ),
    ora(
        "ora_nogeo",
        "Oracle - table sans géométrie",
        "ISOGEO_TEST_SPATIAL.CLIENTS_ISOGEO",
        "noGeoDataset",
    ),
    # datasets published by services
    served("srv_ds_wms", "Donnée diffusée en WMS", "srv_wms"),
    served("srv_ds_wfs", "Donnée diffusée en WFS", "srv_wfs"),
    served("srv_ds_wmts", "Donnée diffusée en WMTS", "srv_wmts", md_type="rasterDataset"),
    served(
        "srv_ds_wfs_nogeo",
        "Donnée tabulaire diffusée en WFS",
        "srv_wfs_nogeo",
        md_type="noGeoDataset",
        layer="dtng_with_aliases",
        bbox=None,
    ),
    served("srv_ds_efs", "Donnée diffusée en EFS", "srv_efs"),
    served("srv_ds_ems", "Donnée diffusée en EMS", "srv_ems"),
    served(
        "srv_ds_multi",
        "Donnée diffusée par plusieurs services",
        "srv_wms",
        "srv_wfs",
        "srv_efs",
        "srv_ems",
    ),
    # metadata sheet content
    md("md_full", "Fiche complète", **FULL_SHEET),
    md("md_minimal", "Fiche minimale"),
    md(
        "md_resource",
        "Ressource non géographique",
        "resource",
        abstract="Document sans dimension géographique.",
    ),
]


def fillers(
    count=40,
    themes=("commune", "eau", "voirie", "bâti", "végétation"),
    formats=("shp", "geojson", "postgis", None),
):
    """Pagination (more than 4 pages of 10), owner filter (2 workgroups), text and keyword
    search."""
    return [
        md(
            "filler_{:02d}".format(i),
            "Remplissage {:02d} - {}".format(i, themes[i % len(themes)]),
            wg="1" if i <= 24 else "2",
            format=formats[i % len(formats)],
            keywords=[themes[i % len(themes)]] + (["accès piétons"] if i <= 6 else []),
            abstract="Fiche de remplissage sur le thème {}.".format(themes[i % len(themes)]),
        )
        for i in range(1, count + 1)
    ]


METADATA += fillers()
