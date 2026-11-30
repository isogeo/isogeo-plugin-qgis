"""Geographic filter on a project layer: a polygon layer is added to the project, offered in the
geofilter combobox after the next search, and selecting it sends a spatially filtered search."""

from qgis.core import QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer

from scenarios import common

LAYER_NAME = "emprise_recette"
BRITTANY_WKT = "POLYGON((-5.2 47.2, -1.0 47.2, -1.0 48.9, -5.2 48.9, -5.2 47.2))"


def add_polygon_layer():
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326", LAYER_NAME, "memory")
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt(BRITTANY_WKT))
    layer.dataProvider().addFeatures([feature])
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)


def run(h):
    common.open_plugin(h)
    f = h.form
    total_before = h.plugin.results_count
    add_polygon_layer()
    # a Reset refreshes the filter comboboxes, whose geofilter lists the project layers
    common.search_and_wait(h, lambda: h.click(f.btn_reinit))
    h.check("layer_offered", f.cbb_geofilter.findText(LAYER_NAME) >= 0)
    sent = common.search_and_wait(h, lambda: h.choose(f.cbb_geofilter, text=LAYER_NAME))
    st = h.state("geofilter_applied")
    h.shot("geofilter_applied", f)
    url = st["plugin"]["api_current_url"] or ""
    h.check("filtered_search_sent", sent and "box=" in url and "rel=" in url, url=url)
    h.check("geofilter_kept", common.combo(st, "cbb_geofilter").get("current") == LAYER_NAME)
    after = h.plugin.results_count
    h.check("fewer_results", after < total_before, before=total_before, after=after)
    h.check("no_exception", not any(e["kind"] == "exception" for e in h.events))
