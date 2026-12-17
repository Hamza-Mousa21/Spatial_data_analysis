"""
يضيف طبقتَي buildings_pop و containers إلى مشروع QGIS: final_project.qgz

شغّله من داخل QGIS (Python Console) أو بـ python-qgis.
"""

import os
import shutil
import sys
from qgis.core import (
    QgsApplication, QgsProject, QgsVectorLayer, QgsSymbol,
    QgsGraduatedSymbolRenderer, QgsStyle, QgsRendererRange,
    QgsSimpleMarkerSymbolLayer, QgsUnitTypes, QgsRendererCategory,
    QgsCategorizedSymbolRenderer,
)
from qgis.PyQt.QtGui import QColor

PROJECT = "final_project.qgz"
GPKG = "nablus.gpkg"
BLD_NAME = "nablus — buildings_pop"
BIN_NAME = "nablus — containers"
GROUP = "توزيع السكان والحاويات"


def main():
    QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", ""), True)
    app = QgsApplication([], False)
    app.initQgis()
    try:
        project = QgsProject.instance()
        project.setFileName(os.path.abspath(PROJECT))
        if not project.read(PROJECT):
            print("خطأ: ما فتح المشروع", PROJECT)
            return 1

        # احذف نسخاً قديمة من نفس الطبقتين ومن المجموعة القديمة
        for lyr in list(project.mapLayers().values()):
            if lyr.name() in (BLD_NAME, BIN_NAME):
                project.removeMapLayer(lyr.id())
        root = project.layerTreeRoot()
        for node in list(root.children()):
            if node.name() == GROUP:
                root.removeChildNode(node)

        uri = lambda name: f"{GPKG}|layername={name}"

        # 1) المباني مع السكان وعدد الحاويات: تدرّج حسب السكان
        b = QgsVectorLayer(uri("buildings_pop"), BLD_NAME, "ogr")
        if not b.isValid():
            print("خطأ: ما انفتحت buildings_pop. شغّل 05_buildings_bins.py أولاً.")
            return 1
        ramp = QgsStyle.defaultStyle().colorRamp("YlOrRd")
        rngs = []
        for i, (lo, hi, label) in enumerate(
                ((0, 5, "0 – 5"), (5, 15, "5 – 15"), (15, 40, "15 – 40"),
                 (40, 100, "40 – 100"), (100, 10000, "أكثر من 100"))):
            sym = QgsSymbol.defaultSymbol(b.geometryType())
            sym.setColor(ramp.color(0.15 + 0.2 * i))
            sym.symbolLayer(0).setStrokeColor(QColor("#7f0000"))
            sym.symbolLayer(0).setStrokeWidth(0.2)
            rngs.append(QgsRendererRange(lo, hi, sym, label))
        b.setRenderer(QgsGraduatedSymbolRenderer("pop", rngs))
        b.setOpacity(0.85)

        # 2) الحاويات: مربع 1 م × 1 م — لون مختلف للحاوية المشتركة
        c = QgsVectorLayer(uri("containers"), BIN_NAME, "ogr")
        if not c.isValid():
            print("خطأ: ما انفتحت containers.")
            return 1

        def square(color, stroke):
            sym = QgsSymbol.defaultSymbol(c.geometryType())
            sl = QgsSimpleMarkerSymbolLayer()
            sl.setShape(QgsSimpleMarkerSymbolLayer.Shape.Square)
            sl.setSize(2.0)
            sl.setSizeUnit(QgsUnitTypes.RenderMillimeters)
            sl.setColor(QColor(color))
            sl.setStrokeColor(QColor(stroke))
            sl.setStrokeWidth(0.2)
            sym.changeSymbolLayer(0, sl)
            return sym

        if "kind" in [f.name() for f in c.fields()]:
            cats = [
                QgsRendererCategory("building", square("#1b5e20", "#0d3311"),
                                    "حاوية مبنى"),
                QgsRendererCategory("shared", square("#0d47a1", "#062a63"),
                                    "حاوية مشتركة لمجموعة"),
            ]
            c.setRenderer(QgsCategorizedSymbolRenderer("kind", cats))
        else:
            c.renderer().setSymbol(square("#1b5e20", "#0d3311"))

        group = root.insertGroup(0, GROUP)
        for lyr in (b, c):
            project.addMapLayer(lyr, False)
            group.addLayer(lyr)

        backup = PROJECT.replace(".qgz", "_backup.qgz")
        if os.path.exists(PROJECT) and not os.path.exists(backup):
            shutil.copy2(PROJECT, backup)   # نسخة أصلية مرة واحدة فقط
        if not project.write():
            print("خطأ: ما انحفظ المشروع")
            return 1
        print("تم: أضفت الطبقتين إلى", PROJECT)
        return 0
    finally:
        QgsApplication.exitQgis()


if __name__ == "__main__":
    sys.exit(main())
