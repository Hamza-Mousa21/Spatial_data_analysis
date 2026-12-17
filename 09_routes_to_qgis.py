"""
يضيف خطة الشاحنات إلى مشروع QGIS: final_project.qgz

المجموعة: خطوط جمع النفايات
  nablus — collection_routes  خطوط المسار، لون لكل شاحنة
  nablus — route_stops       وقفات الحاويات
  nablus — depot             المستودع
"""

import os
import shutil
import sys
from qgis.core import (
    QgsApplication, QgsProject, QgsVectorLayer, QgsSymbol,
    QgsCategorizedSymbolRenderer, QgsRendererCategory,
    QgsSimpleMarkerSymbolLayer, QgsSimpleLineSymbolLayer, QgsUnitTypes,
)
from qgis.PyQt.QtGui import QColor

PROJECT = "final_project_routes.qgz"      # ملف منفصل حتى لا يمسحه QGIS المفتوح
SOURCE = "final_project.qgz"              # الأساس لو لم يكن الملف موجوداً
GPKG = "nablus.gpkg"
GROUP = "خطوط جمع النفايات"
NAMES = {
    "collection_routes": "nablus — collection_routes",
    "route_stops": "nablus — route_stops",
    "depot": "nablus — depot",
}
COLOURS = ["#e53935", "#1e88e5", "#43a047", "#fb8c00", "#8e24aa", "#00acc1",
           "#6d4c41", "#c0ca33", "#d81b60", "#3949ab", "#00897b", "#f4511e",
           "#7cb342", "#5e35b1", "#039be5", "#afb42b", "#e64a19", "#0097a7",
           "#546e7a", "#8d6e63"]


def main():
    QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", ""), True)
    app = QgsApplication([], False)
    app.initQgis()
    if not os.path.exists(PROJECT):
        shutil.copyfile(SOURCE, PROJECT)
    try:
        project = QgsProject.instance()
        project.setFileName(os.path.abspath(PROJECT))
        if not project.read(PROJECT):
            print("خطأ: ما فتح المشروع", PROJECT)
            return 1

        for lyr in list(project.mapLayers().values()):
            if lyr.name() in NAMES.values():
                project.removeMapLayer(lyr.id())
        root = project.layerTreeRoot()
        for node in list(root.children()):
            if node.name() == GROUP:
                root.removeChildNode(node)

        gpkg = os.path.abspath(GPKG)          # مسار كامل حتى يفتح من أي مكان
        uri = lambda name: f"{gpkg}|layername={name}"

        # 1) المسارات: لون لكل شاحنة
        r = QgsVectorLayer(uri("collection_routes"), NAMES["collection_routes"], "ogr")
        if not r.isValid():
            print("خطأ: ما انفتحت collection_routes. شغّل 08_truck_plan.py أولاً.")
            return 1
        trucks = sorted({int(f["truck"]) for f in r.getFeatures()})
        cats = []
        for k, t in enumerate(trucks):
            sym = QgsSymbol.defaultSymbol(r.geometryType())
            sl = QgsSimpleLineSymbolLayer()
            sl.setColor(QColor(COLOURS[k % len(COLOURS)]))
            sl.setWidth(0.7)
            sl.setWidthUnit(QgsUnitTypes.RenderMillimeters)
            sym.changeSymbolLayer(0, sl)
            cats.append(QgsRendererCategory(t, sym, f"شاحنة {t}"))
        r.setRenderer(QgsCategorizedSymbolRenderer("truck", cats))

        # 2) الوقفات: دوائر صغيرة
        s = QgsVectorLayer(uri("route_stops"), NAMES["route_stops"], "ogr")
        if not s.isValid():
            print("خطأ: ما انفتحت route_stops.")
            return 1
        sym = QgsSymbol.defaultSymbol(s.geometryType())
        sl = QgsSimpleMarkerSymbolLayer()
        sl.setShape(QgsSimpleMarkerSymbolLayer.Shape.Circle)
        sl.setSize(1.6)
        sl.setSizeUnit(QgsUnitTypes.RenderMillimeters)
        sl.setColor(QColor("#263238"))
        sl.setStrokeColor(QColor("#ffffff"))
        sl.setStrokeWidth(0.1)
        sym.changeSymbolLayer(0, sl)
        s.renderer().setSymbol(sym)

        # 3) المستودع: مثلث أحمر
        d = QgsVectorLayer(uri("depot"), NAMES["depot"], "ogr")
        if d.isValid():
            sym = QgsSymbol.defaultSymbol(d.geometryType())
            sl = QgsSimpleMarkerSymbolLayer()
            sl.setShape(QgsSimpleMarkerSymbolLayer.Shape.Triangle)
            sl.setSize(4.0)
            sl.setSizeUnit(QgsUnitTypes.RenderMillimeters)
            sl.setColor(QColor("#d50000"))
            sl.setStrokeColor(QColor("#ffffff"))
            sym.changeSymbolLayer(0, sl)
            d.renderer().setSymbol(sym)

        group = root.insertGroup(0, GROUP)
        for lyr in (r, s, d):
            if lyr.isValid():
                project.addMapLayer(lyr, False)
                group.addLayer(lyr)

        if not project.write():
            print("خطأ: ما انحفظ المشروع")
            return 1
        print("تم: أضفت", len(trucks), "شاحنة إلى", PROJECT)
        return 0
    finally:
        QgsApplication.exitQgis()


if __name__ == "__main__":
    sys.exit(main())
