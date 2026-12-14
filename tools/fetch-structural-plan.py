"""Download the approved Nablus structural plan (المخطط الهيكلي) land-use polygons.

Source: GeoMOLG, the Palestinian Ministry of Local Government geoportal.
  https://geomolg.ps  ->  ArcGIS service "UrbanMasterPlans_Approved_03"
  layer 1 "Approved Urban Master Plans - Thematic | المخططات الهيكلية المصدقة - بالالوان"

This is a small wrapper. The downloader is structural-plan.mjs, the same module
the app server uses, so the data is fetched in one place only.

Run:
    python tools/fetch-structural-plan.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parent.parent / "structural-plan.mjs"


def main():
    if not MODULE.exists():
        sys.exit("structural-plan.mjs is missing next to this project.")
    node = shutil.which("node")
    if not node:
        sys.exit("Node.js 22 or newer is needed. Install it, then run this again.")
    return subprocess.call([node, str(MODULE)], cwd=str(MODULE.parent))


if __name__ == "__main__":
    sys.exit(main())
