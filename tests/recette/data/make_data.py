"""Generate the small test files the seeded metadata point to (run once, outputs are versioned).

Run with QGIS's Python (GDAL/OGR needed):
    "C:/Program Files/QGIS 3.44.8/bin/python-qgis-ltr.bat" tests/recette/data/make_data.py
"""

import array
import json
from pathlib import Path

from osgeo import gdal, ogr, osr

gdal.UseExceptions()
HERE = Path(__file__).resolve().parent
POIS = (
    ("Mairie", "administration", 2.3522, 48.8566),
    ("Gare", "transport", 2.3553, 48.8809),
    ("Bibliothèque", "culture", 2.3765, 48.8338),
    ("Piscine", "sport", 2.3300, 48.8270),
    ("Marché", "commerce", 2.3920, 48.8620),
)
COMMUNES = (
    ("99001", "Commune Alpha", 1200),
    ("99002", "Commune Bêta", 860),
    ("99003", "Commune Gamma", 4300),
)


def lambert93():
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2154)
    return srs


def write_geojson():
    features = [
        {
            "type": "Feature",
            "properties": {"nom": name, "categorie": category},
            "geometry": {"type": "Point", "coordinates": [x, y]},
        }
        for name, category, x, y in POIS
    ]
    collection = {"type": "FeatureCollection", "name": "points_interet", "features": features}
    text = json.dumps(collection, ensure_ascii=False, indent=1)
    (HERE / "points_interet.geojson").write_text(text, encoding="utf-8")


def write_shapefile():
    path, side = HERE / "communes_fictives.shp", 2000
    driver = ogr.GetDriverByName("ESRI Shapefile")
    if path.exists():
        driver.DeleteDataSource(str(path))
    ds = driver.CreateDataSource(str(path))
    layer = ds.CreateLayer("communes_fictives", lambert93(), ogr.wkbPolygon, ["ENCODING=UTF-8"])
    for name, width in (("code", 5), ("nom", 50)):
        field = ogr.FieldDefn(name, ogr.OFTString)
        field.SetWidth(width)
        layer.CreateField(field)
    layer.CreateField(ogr.FieldDefn("population", ogr.OFTInteger))
    for i, row in enumerate(COMMUNES):
        x0, y0, x1, y1 = 650000 + i * side, 6860000, 650000 + (i + 1) * side, 6860000 + side
        ring = "POLYGON(({0} {1},{2} {1},{2} {3},{0} {3},{0} {1}))".format(x0, y0, x1, y1)
        feature = ogr.Feature(layer.GetLayerDefn())
        for field, value in zip(("code", "nom", "population"), row):
            feature.SetField(field, value)
        feature.SetGeometry(ogr.CreateGeometryFromWkt(ring))
        layer.CreateFeature(feature)
    ds = None  # flush to disk


def write_geotiff():
    size, pixel = 20, 100
    path = str(HERE / "altitude_fictive.tif")
    ds = gdal.GetDriverByName("GTiff").Create(path, size, size, 1, gdal.GDT_Float32)
    ds.SetGeoTransform((650000, pixel, 0, 6862000, 0, -pixel))
    ds.SetProjection(lambert93().ExportToWkt())
    band = ds.GetRasterBand(1)
    values = array.array("f", [100.0 + row * 5 + col for row in range(size) for col in range(size)])
    band.WriteRaster(0, 0, size, size, values.tobytes())
    band.SetNoDataValue(-9999)
    ds = None  # flush to disk


if __name__ == "__main__":
    write_geojson()
    write_shapefile()
    write_geotiff()
    print("\n".join(sorted(p.name for p in HERE.iterdir() if p.suffix != ".py")))
