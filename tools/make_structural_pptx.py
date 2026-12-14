"""Build the structural plan (المخطط الهيكلي) and workflow deck for Nablus Bin.

Run: python tools/make_structural_pptx.py
Output: Nablus-Bin-Structural-Plan.pptx in the project folder, and a map figure
in tmp-shots/plan-figure.png that is embedded in the deck.
"""
import json
import math
import re
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
SHOTS = ROOT / 'tmp-shots'
OUT = ROOT / 'Nablus-Bin-Structural-Plan.pptx'

INK = RGBColor(0x1B, 0x24, 0x21)
SOFT = RGBColor(0x5B, 0x6B, 0x66)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
TEAL_D = RGBColor(0x0B, 0x4F, 0x4A)
RUST = RGBColor(0xB4, 0x47, 0x2B)
TINT = RGBColor(0xEE, 0xF4, 0xF2)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
AMBER = RGBColor(0xB4, 0x53, 0x09)

# ---------------------------------------------------------------- project data
plan = json.loads((DATA / 'structural_plan.json').read_text(encoding='utf-8'))
boundary = json.loads((DATA / 'boundary.json').read_text(encoding='utf-8'))

GROUPS = [
    ('البلدة القديمة', 'Old city', r'البلدة القديمة', '#8A4B2A'),
    ('سكن أ', 'Housing A', r'سكن أ', '#1F7A4D'),
    ('سكن ب', 'Housing B', r'سكن ب', '#4E9C6A'),
    ('سكن ج', 'Housing C', r'سكن ج', '#8CC39C'),
    ('مركز تجاري رئيسي', 'Main commercial centre', r'مركز تجاري', '#B02418'),
    ('تجاري', 'Local commercial', r'تجاري', '#E0723F'),
    ('صناعي وحرفي', 'Industry and crafts', r'صناع|حرفي|محاجر', '#7C3AED'),
    ('مباني عامة وخدمات', 'Public buildings', r'مباني عامة|سفارات|محطة تنقية|مواقف', '#1D4ED8'),
    ('مناطق خضراء', 'Green areas', r'حدائق|حديقة|خضراء|حرم|واد', '#3F9E4F'),
    ('آثار', 'Archaeology', r'أثار|آثار', '#A16207'),
    ('مقابر', 'Cemeteries', r'مقابر', '#6B7280'),
    ('مخيمات', 'Refugee camps', r'مخيمات', '#B91C1C'),
    ('زراعي', 'Agricultural', r'زراعي|زراعية', '#A3A02C'),
    ('شوارع', 'Road reservations', r'شارع', '#8A8F87'),
    ('أراضي دولة', 'State land', r'اراضي دولة', '#0E7490'),
]


def group_of(name):
    for arabic, english, pattern, color in GROUPS:
        if re.search(pattern, name):
            return arabic, english, color
    return 'غير محدد', 'Unclassified', '#7A8A7C'


def ring_area_m2(ring):
    lat0 = sum(p[1] for p in ring) / len(ring)
    k = 111320.0
    total = 0.0
    for i in range(len(ring)):
        x1, y1 = ring[i][0] * k * math.cos(math.radians(lat0)), ring[i][1] * k
        x2, y2 = ring[(i + 1) % len(ring)][0] * k * math.cos(math.radians(lat0)), ring[(i + 1) % len(ring)][1] * k
        total += x1 * y2 - x2 * y1
    return abs(total / 2)


counts, areas = Counter(), Counter()
for feature in plan['features']:
    arabic, english, color = group_of(feature['properties']['land_use'])
    counts[arabic] += 1
    areas[arabic] += ring_area_m2(feature['geometry']['coordinates'][0]) / 1e6


def hex_rgb(value):
    value = value.lstrip('#')
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def make_map_figure():
    """Draw the real plan polygons to a PNG for the map slide."""
    SHOTS.mkdir(exist_ok=True)
    rings = [f['geometry']['coordinates'][0] for f in boundary['features']]
    lons = [p[0] for ring in rings for p in ring]
    lats = [p[1] for ring in rings for p in ring]
    lon0, lon1, lat0, lat1 = min(lons), max(lons), min(lats), max(lats)
    cos_lat = math.cos(math.radians((lat0 + lat1) / 2))

    width, height = 2600, 1560
    pad = 60
    span_lon = (lon1 - lon0) * cos_lat
    span_lat = lat1 - lat0
    scale = min((width - 2 * pad) / span_lon, (height - 2 * pad) / span_lat)
    off_x = (width - span_lon * scale) / 2
    off_y = (height - span_lat * scale) / 2

    def project(point):
        x = off_x + (point[0] - lon0) * cos_lat * scale
        y = height - off_y - (point[1] - lat0) * scale
        return (x, y)

    image = Image.new('RGB', (width, height), (247, 250, 249))
    draw = ImageDraw.Draw(image, 'RGBA')

    zones = []
    for feature in plan['features']:
        ring = feature['geometry']['coordinates'][0]
        arabic, english, color = group_of(feature['properties']['land_use'])
        zones.append((ring_area_m2(ring), ring, color))
    zones.sort(key=lambda item: -item[0])

    for _, ring, color in zones:
        points = [project(p) for p in ring]
        if len(points) < 3:
            continue
        r, g, b = hex_rgb(color)
        draw.polygon(points, fill=(r, g, b, 120), outline=(r, g, b, 210))

    for ring in rings:
        points = [project(p) for p in ring]
        draw.line(points + [points[0]], fill=(27, 36, 33, 235), width=4)

    path = SHOTS / 'plan-figure.png'
    image.save(path)
    return path


# ---------------------------------------------------------------- deck helpers
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]

FOOT = "Nablus Bin - Structural plan layer and project workflow"
page = {"n": 0}


def slide(footer=True):
    s = prs.slides.add_slide(BLANK)
    page["n"] += 1
    if footer:
        tb = s.shapes.add_textbox(Inches(0.7), Inches(6.95), Inches(9), Inches(0.3))
        p = tb.text_frame.paragraphs[0]
        r = p.add_run(); r.text = FOOT
        r.font.size = Pt(9); r.font.color.rgb = SOFT
        tb.text_frame.margin_left = 0
        num = s.shapes.add_textbox(Inches(11.9), Inches(6.95), Inches(0.75), Inches(0.3))
        p2 = num.text_frame.paragraphs[0]
        p2.alignment = PP_ALIGN.RIGHT
        r2 = p2.add_run(); r2.text = str(page["n"])
        r2.font.size = Pt(9); r2.font.color.rgb = SOFT
    return s


def head(s, kicker, title, sub=None):
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.7), Inches(0.55), Inches(0.09), Inches(0.62))
    bar.fill.solid(); bar.fill.fore_color.rgb = TEAL
    bar.line.fill.background(); bar.shadow.inherit = False
    k = s.shapes.add_textbox(Inches(0.98), Inches(0.5), Inches(11.5), Inches(0.3))
    p = k.text_frame.paragraphs[0]
    r = p.add_run(); r.text = kicker.upper(); r.font.size = Pt(10); r.font.bold = True
    r.font.color.rgb = TEAL
    t = s.shapes.add_textbox(Inches(0.98), Inches(0.72), Inches(11.5), Inches(0.55))
    p = t.text_frame.paragraphs[0]
    r = p.add_run(); r.text = title; r.font.size = Pt(25); r.font.bold = True; r.font.color.rgb = INK
    if sub:
        u = s.shapes.add_textbox(Inches(0.98), Inches(1.24), Inches(11.5), Inches(0.32))
        p = u.text_frame.paragraphs[0]
        r = p.add_run(); r.text = sub; r.font.size = Pt(12); r.font.color.rgb = SOFT


def bullets(s, items, x, y, w, h, size=15, color=INK, gap=9, numbered=False, dot=True):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        p.line_spacing = 1.08
        lead, rest = item if isinstance(item, tuple) else (None, item)
        pre = (f"{i+1}.   " if numbered else ("\u2022   " if dot else ""))
        if pre:
            r0 = p.add_run(); r0.text = pre
            r0.font.size = Pt(size); r0.font.bold = True
            r0.font.color.rgb = TEAL if dot else INK
        if lead:
            r = p.add_run(); r.text = lead + " "
            r.font.size = Pt(size); r.font.bold = True; r.font.color.rgb = INK
        r2 = p.add_run(); r2.text = rest
        r2.font.size = Pt(size); r2.font.color.rgb = color
    return tb


def box(s, text, x, y, w, h, fill=TINT, line=TEAL, size=13, bold=False, ink=INK,
        radius=0.06, align=PP_ALIGN.CENTER, dash=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
        sub_ink=SOFT):
    sh = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            sh.adjustments[0] = radius
        except Exception:
            pass
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid(); sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(1)
        if dash:
            sh.line.dash_style = dash
    sh.shadow.inherit = False
    tf = sh.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.08); tf.margin_right = Inches(0.08)
    tf.margin_top = Inches(0.04); tf.margin_bottom = Inches(0.04)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = 1.0
        r = p.add_run(); r.text = ln
        r.font.size = Pt(size if i == 0 else max(size - 3, 9))
        r.font.bold = bold
        r.font.color.rgb = ink if i == 0 else sub_ink
    return sh


def arrow(s, x1, y1, x2, y2, color=TEAL, width=1.25, head=True, dash=None):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    if dash:
        c.line.dash_style = dash
    if head:
        ln = c.line._get_or_add_ln()
        el = ln.makeelement(qn('a:tailEnd'), {'type': 'triangle', 'w': 'med', 'len': 'med'})
        ln.append(el)
    return c


def table(s, rows, x, y, w, cols, row_h=0.4, size=11.5, header=True):
    shp = s.shapes.add_table(len(rows), len(cols), Inches(x), Inches(y), Inches(w), Inches(row_h * len(rows)))
    tbl = shp.table
    tbl.first_row = header
    tbl.horz_banding = False
    total = sum(cols)
    for i, cw in enumerate(cols):
        tbl.columns[i].width = Inches(w * cw / total)
    for r, row in enumerate(rows):
        tbl.rows[r].height = Inches(row_h)
        for c, val in enumerate(row):
            cell = tbl.cell(r, c)
            cell.margin_left = Inches(0.08); cell.margin_right = Inches(0.06)
            cell.margin_top = Inches(0.02); cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if header and r == 0:
                cell.fill.fore_color.rgb = TEAL_D
            else:
                cell.fill.fore_color.rgb = WHITE if r % 2 else TINT
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            run = p.add_run(); run.text = str(val)
            run.font.size = Pt(size)
            if header and r == 0:
                run.font.bold = True; run.font.color.rgb = WHITE
            else:
                run.font.color.rgb = INK
                if c == 0:
                    run.font.bold = True


def code(s, lines, x, y, w, h, size=11.5):
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.adjustments[0] = 0.04
    sh.fill.solid(); sh.fill.fore_color.rgb = RGBColor(0x12, 0x1E, 0x1B)
    sh.line.fill.background(); sh.shadow.inherit = False
    tf = sh.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.14); tf.margin_top = Inches(0.1); tf.margin_bottom = Inches(0.08)
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.line_spacing = 1.1
        p.space_before = Pt(0); p.space_after = Pt(0)
        r = p.add_run(); r.text = line
        r.font.name = 'Consolas'
        r.font.size = Pt(size)
        r.font.color.rgb = RGBColor(0xD7, 0xE8, 0xE3) if not line.startswith('#') else RGBColor(0x8F, 0xB3, 0xA9)
    return sh


# ---------------------------------------------------------------- 1. cover
s = slide(footer=False)
band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.28))
band.fill.solid(); band.fill.fore_color.rgb = TEAL_D; band.line.fill.background(); band.shadow.inherit = False
k = s.shapes.add_textbox(Inches(0.9), Inches(1.15), Inches(11), Inches(0.3))
p = k.text_frame.paragraphs[0]
r = p.add_run(); r.text = "STRUCTURAL PLAN LAYER  -  PROJECT WORKFLOW  -  NEW DEVICE SETUP"
r.font.size = Pt(12); r.font.bold = True; r.font.color.rgb = TEAL
t = s.shapes.add_textbox(Inches(0.9), Inches(1.55), Inches(11.6), Inches(1.9))
tf = t.text_frame
r = tf.paragraphs[0].add_run(); r.text = "المخطط الهيكلي on the map"
r.font.size = Pt(50); r.font.bold = True; r.font.color.rgb = INK
p = tf.add_paragraph()
r = p.add_run(); r.text = "How the land-use layer works, and how the project runs"
r.font.size = Pt(23); r.font.color.rgb = TEAL_D
u = s.shapes.add_textbox(Inches(0.9), Inches(3.5), Inches(11), Inches(0.5))
p = u.text_frame.paragraphs[0]
r = p.add_run(); r.text = "Nablus Bin  -  waste collection planning  -  December 2026"
r.font.size = Pt(13); r.font.color.rgb = SOFT

cards = [
    ("2,945 plan zones", "approved structural plan of Nablus"),
    ("15 land-use groups", "from housing to road reservations"),
    ("1 data source", "GeoMOLG portal, Ministry of Local Government"),
]
for i, (big, small) in enumerate(cards):
    x = 0.9 + i * 3.95
    box(s, "", x, 4.25, 3.55, 1.3, fill=TINT, line=None)
    tb = s.shapes.add_textbox(Inches(x + 0.22), Inches(4.4), Inches(3.1), Inches(0.4))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run(); r.text = big; r.font.size = Pt(19); r.font.bold = True; r.font.color.rgb = TEAL_D
    tb2 = s.shapes.add_textbox(Inches(x + 0.22), Inches(4.85), Inches(3.15), Inches(0.6))
    p = tb2.text_frame.paragraphs[0]
    p.line_spacing = 1.1
    r = p.add_run(); r.text = small; r.font.size = Pt(11); r.font.color.rgb = SOFT

note = s.shapes.add_textbox(Inches(0.9), Inches(6.4), Inches(11.4), Inches(0.4))
p = note.text_frame.paragraphs[0]
r = p.add_run(); r.text = "Every number in this deck comes from the project files and from the GeoMOLG service. Estimates are marked as estimates."
r.font.size = Pt(10); r.font.color.rgb = SOFT

# ---------------------------------------------------------------- 2. contents
s = slide()
head(s, "Contents", "Three parts")
parts = [
    ("1", "The structural plan", "What المخطط الهيكلي is, why the map shows it, and the real source of the data."),
    ("2", "The workflow", "How the data is downloaded, how the layer reaches the map, and how the app serves a request."),
    ("3", "A new device", "What to install, the commands to run, and the checks that prove it works."),
]
for i, (num, title, text) in enumerate(parts):
    y = 1.75 + i * 1.28
    box(s, num, 0.85, y, 0.85, 0.95, fill=TEAL, ink=WHITE, size=20, bold=True)
    tb = s.shapes.add_textbox(Inches(1.95), Inches(y + 0.02), Inches(9.9), Inches(0.35))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run(); r.text = title; r.font.size = Pt(16); r.font.bold = True; r.font.color.rgb = TEAL_D
    tb2 = s.shapes.add_textbox(Inches(1.95), Inches(y + 0.4), Inches(10.1), Inches(0.55))
    tf2 = tb2.text_frame
    tf2.word_wrap = True
    tf2.margin_left = 0
    p2 = tf2.paragraphs[0]
    p2.line_spacing = 1.05
    r2 = p2.add_run(); r2.text = text; r2.font.size = Pt(12.5); r2.font.color.rgb = INK
box(s, "Short answer for part 3: install Node.js 22 or newer, run npm install, then npm start. The plan download needs Python 3.10 or newer.",
    0.85, 5.85, 11.65, 0.75, fill=TINT, line=None, size=13, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 3. what it is
s = slide()
head(s, "Part 1  -  the structural plan", "What المخطط الهيكلي means",
     "Municipal offices call it the structural plan. In English it is the urban master plan.")
box(s, "المخطط الهيكلي\nUrban master plan", 0.85, 1.75, 3.5, 1.15, fill=TEAL, ink=WHITE, sub_ink=WHITE, size=17, bold=True)
bullets(s, [
    ("It is a map of land use.", "Each area gets one allowed use: housing, commerce, industry, public buildings, green space."),
    ("It sets building rules.", "The plan also holds the rules for each use: floors, height, setbacks, plot size."),
    ("It is approved by law.", "The Ministry of Local Government and the higher planning council approve it. Builders must follow it."),
    ("Municipal planners use it daily.", "It shows where the city will grow, and which streets and areas are reserved."),
], 0.85, 3.15, 11.5, 3.0, size=14, gap=13)
box(s, "In the app: one reference layer, 15 coloured groups, off by default, loaded on demand.",
    0.85, 4.95, 11.5, 0.65, fill=TINT, line=None, size=12.5, ink=TEAL_D, align=PP_ALIGN.LEFT)
box(s, "Nablus city plan: approved 2013. The app shows only the approved version.",
    0.85, 5.85, 11.5, 0.5, fill=None, line=None, size=11.5, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 4. why in the app
s = slide()
head(s, "Part 1  -  the structural plan", "Why the waste app shows this layer",
     "The plan is context. It is a reference layer, not a calculation.")
rows = [
    ("Site choice", "Planners see if a proposed container site sits on a road reservation, a green area or a cemetery."),
    ("Future demand", "Areas marked for housing will need containers later. The team can plan ahead."),
    ("Streets", "The plan shows which streets are reserved, so a route can avoid a street that is not built yet."),
    ("Common language", "The municipality, the contractor and the driver see the same map that the planners use."),
]
for i, (title, text) in enumerate(rows):
    y = 1.8 + i * 1.18
    box(s, title, 0.85, y, 2.9, 0.95, fill=TINT, line=TEAL, size=14, bold=True, ink=TEAL_D)
    tb = s.shapes.add_textbox(Inches(4.0), Inches(y + 0.1), Inches(8.3), Inches(0.8))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    p = tf.paragraphs[0]
    p.line_spacing = 1.1
    r = p.add_run(); r.text = text
    r.font.size = Pt(13.5); r.font.color.rgb = INK
box(s, "The layer does not change any plan number. It adds a picture behind the bins and the routes.",
    0.85, 6.5, 11.5, 0.4, fill=None, line=None, size=11.5, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 5. the resource
s = slide()
head(s, "Part 1  -  the source", "The resource we used",
     "GeoMOLG is the geoportal of the Palestinian Ministry of Local Government.")
box(s, "GeoMOLG\ngeomolg.ps", 0.85, 1.75, 3.6, 1.25, fill=TEAL, ink=WHITE, sub_ink=WHITE, size=18, bold=True)
rows = [
    ["Item", "Value"],
    ["Owner", "Palestinian Ministry of Local Government (MoLG)"],
    ["Portal", "https://geomolg.ps  -  free, public, no key"],
    ["ArcGIS service", "UrbanMasterPlans_Approved_03"],
    ["Layer", "1  -  المخططات الهيكلية المصدقة - بالالوان"],
    ["Address", "orthophotos.geomolg.ps/adaptor/rest/services/\nUrbanMasterPlans_Approved_03/MapServer/1"],
    ["Access", "ArcGIS REST query (JSON). A session token is needed."],
    ["Licence", "Public government data. Credit MoLG when you show it."],
]
table(s, rows, 0.85, 3.1, 11.5, [2.6, 9.0], row_h=0.38, size=11.5)
box(s, "The plan sheets come from the Nablus engineering department. MoLG publishes them in this portal for the whole country.",
    0.85, 6.35, 11.5, 0.45, fill=None, line=None, size=11.5, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 6. what we got
s = slide()
head(s, "Part 1  -  the data", "What we downloaded",
     "One query for the community نابلس, inside a box around the city.")
stats = [
    ("2,945", "zones"),
    ("234,000", "points"),
    ("15", "groups"),
    ("5.4 MB", "file size"),
]
for i, (big, small) in enumerate(stats):
    x = 0.85 + i * 3.0
    box(s, "", x, 1.8, 2.7, 1.15, fill=TINT, line=TEAL)
    tb = s.shapes.add_textbox(Inches(x + 0.2), Inches(1.95), Inches(2.3), Inches(0.45))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run(); r.text = big; r.font.size = Pt(24); r.font.bold = True; r.font.color.rgb = TEAL_D
    tb2 = s.shapes.add_textbox(Inches(x + 0.2), Inches(2.45), Inches(2.35), Inches(0.35))
    p = tb2.text_frame.paragraphs[0]
    r = p.add_run(); r.text = small; r.font.size = Pt(11.5); r.font.color.rgb = SOFT
bullets(s, [
    ("File", "data/structural_plan.json  -  GeoJSON, WGS 84, about 5.4 MB."),
    ("Status", "all 2,945 zones are مصدق (approved), year 2013, community نابلس."),
    ("Area", "the zones add up to 46.5 km2. Road reservations alone take 24.5 km2."),
    ("Why more than the city", "the approved sheets overlap outside the built-up boundary used by the project."),
    ("Points", "coordinates are rounded to 5 decimals, about one metre on the ground."),
], 0.85, 3.25, 11.5, 3.1, size=14, gap=12)
box(s, "The file is data, not code. You can replace it with a newer download at any time.",
    0.85, 6.4, 11.5, 0.45, fill=None, line=None, size=11.5, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 7. groups table
s = slide()
head(s, "Part 1  -  the data", "The 15 land-use groups",
     "The service returns 39 long names. The app groups them to 15, and keeps the full name for the click.")
rows = [["Group (Arabic)", "English", "Zones", "Area km2"]]
for arabic, english, _, _ in GROUPS:
    rows.append([arabic, english, f"{counts[arabic]:,}", f"{areas[arabic]:.2f}"])
rows.append(["Total", "", f"{sum(counts.values()):,}", f"{sum(areas.values()):.1f}"])
table(s, rows, 0.85, 1.62, 11.5, [3.4, 4.4, 1.6, 1.8], row_h=0.295, size=10.5)

# ---------------------------------------------------------------- 8. fields
s = slide()
head(s, "Part 1  -  the data", "Fields in each zone",
     "Six fields come from the service. The app adds the shape and the area.")
rows = [
    ["Field", "Example", "Use in the app"],
    ["land_use", "سكن أ باحكام خاصة 2", "Group, colour, and the text in the click box"],
    ["community", "نابلس", "Filter: city only"],
    ["approval_year", "2013", "Shown in the click box"],
    ["status", "مخطط هيكلي مصدق", "Check that the zone is approved"],
    ["plan_type", "-", "Empty for this layer"],
    ["plan_area_donum", "-", "Whole plan area, not the zone"],
    ["area (computed)", "5.3", "Zone area in دونم, from the shape"],
]
table(s, rows, 0.85, 1.7, 11.5, [3.0, 3.6, 4.9], row_h=0.45, size=12)
box(s, "The service does not send one area per zone that we can trust. The app measures the shape itself.",
    0.85, 5.7, 11.5, 0.55, fill=None, line=None, size=12, ink=SOFT, align=PP_ALIGN.LEFT)
box(s, "Click a zone on the map: the name in Arabic, the area in دونم, and the approval year.",
    0.85, 6.25, 11.5, 0.55, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 9. map figure
s = slide()
head(s, "Part 1  -  the layer", "The plan on the map", "Drawn from data/structural_plan.json: approved zones, city boundary in dark.")
figure = make_map_figure()
s.shapes.add_picture(str(figure), Inches(0.85), Inches(1.72), width=Inches(7.75))
legend = [(a, e, c) for a, e, _, c in GROUPS]
for i, (arabic, english, color) in enumerate(legend):
    y = 1.82 + i * 0.335
    sw = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(8.95), Inches(y + 0.04), Inches(0.22), Inches(0.16))
    sw.fill.solid(); sw.fill.fore_color.rgb = RGBColor(*hex_rgb(color)[:3])
    sw.line.fill.background(); sw.shadow.inherit = False
    tb = s.shapes.add_textbox(Inches(9.28), Inches(y - 0.03), Inches(3.4), Inches(0.3))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run(); r.text = f"{arabic}   ({counts[arabic]:,})"
    r.font.size = Pt(10); r.font.color.rgb = INK

# ---------------------------------------------------------------- 10. download flow
s = slide()
head(s, "Part 2  -  workflow 1", "How we get the data", "One Python script, standard library only.")
steps = [
    ("1  Read the token", "GeoMOLG changes the token often. The script asks the portal for a new one."),
    ("2  Query the layer", "Community = نابلس, inside the box 35.19,32.19,35.31,32.27, 1,000 rows per page."),
    ("3  Clean the shapes", "Keep the outer ring. Round to 5 decimals. Keep six fields."),
    ("4  Save the file", "data/structural_plan.json, with source and date inside."),
]
for i, (title, text) in enumerate(steps):
    x = 0.85 + i * 3.05
    box(s, title, x, 1.8, 2.75, 0.75, fill=TEAL, ink=WHITE, size=12.5, bold=True)
    tb = s.shapes.add_textbox(Inches(x), Inches(2.65), Inches(2.75), Inches(1.1))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    p = tf.paragraphs[0]
    p.line_spacing = 1.08
    r = p.add_run(); r.text = text
    r.font.size = Pt(11.5); r.font.color.rgb = INK
    if i < 3:
        arrow(s, x + 2.8, 2.17, x + 3.0, 2.17, color=TEAL)
code(s, [
    "# download or refresh the plan layer",
    "python tools/fetch-structural-plan.py",
    "",
    "# it prints:",
    "polygons for Nablus : 2945",
    "saved 2945 zones to data/structural_plan.json",
], 0.85, 4.1, 6.6, 2.25)
box(s, "Run it again when MoLG publishes a new plan.\nThe app reads the file. No code change is needed.", 7.8, 4.3, 4.55, 1.0,
    fill=TINT, line=None, size=12.5, ink=TEAL_D, align=PP_ALIGN.LEFT)
box(s, "The token is public. No account, no key, no password.", 7.8, 5.5, 4.55, 0.6,
    fill=None, line=None, size=11.5, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 11. layer flow
s = slide()
head(s, "Part 2  -  workflow 2", "How the layer reaches the map", "The file loads only when the user checks the box.")
steps = [
    ("1  Checkbox", "The user checks المخطط الهيكلي in the layer panel."),
    ("2  Request", "GET /api/structural-plan, once."),
    ("3  Prepare", "Project the points, keep a bounding box, measure the area in دونم."),
    ("4  Draw", "SVG polygons that touch the current view only."),
]
for i, (title, text) in enumerate(steps):
    x = 0.85 + i * 3.05
    box(s, title, x, 1.75, 2.75, 0.6, fill=TEAL if i == 0 else TINT,
        ink=WHITE if i == 0 else INK, size=12.5, bold=True)
    tb = s.shapes.add_textbox(Inches(x), Inches(2.45), Inches(2.75), Inches(0.9))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    p = tf.paragraphs[0]
    p.line_spacing = 1.08
    r = p.add_run(); r.text = text
    r.font.size = Pt(11.5); r.font.color.rgb = INK
    if i < 3:
        arrow(s, x + 2.8, 2.05, x + 3.0, 2.05, color=TEAL)
bullets(s, [
    ("Off by default", "The map starts without the plan. The other layers stay clear."),
    ("In view only", "About 2,900 of 2,945 zones show at city scale. Panning adds the rest."),
    ("Click", "A zone shows its full land-use name, its area in دونم, and the year."),
    ("Uncheck", "The polygons go away at once. The data stays in memory."),
], 0.85, 3.35, 11.5, 2.6, size=14, gap=12)
box(s, "Measured on 14 December 2026: 2,915 polygons drawn at city scale, 0 after unchecking, and a click on a zone gave سكن أ · 5.3 دونم · 2013.",
    0.85, 6.15, 11.5, 0.6, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 12. app screens
s = slide()
head(s, "Part 2  -  workflow 3", "The four screens of the app", "One map, four jobs. The tab changes the tools and the layers.")
screens = [
    ("جولات الجمع", "Driver view", "Trip, stop order, status per stop, shortest way to the next stop."),
    ("تخطيط الحاويات", "Planning", "250 sites, coverage at 150 m, service areas, area route and disposal."),
    ("متابعة الجمع", "Supervision", "Which stops are done or blocked. Shared with every screen on the same server."),
    ("الترحيل", "Transfer", "Route from Al-Sairafi station to Zahrat al-Finjan landfill."),
]
for i, (arabic, english, text) in enumerate(screens):
    x = 0.85 + i * 3.05
    box(s, arabic, x, 1.75, 2.75, 0.7, fill=TEAL, ink=WHITE, size=14, bold=True)
    tb = s.shapes.add_textbox(Inches(x), Inches(2.6), Inches(2.75), Inches(1.7))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    p = tf.paragraphs[0]
    r = p.add_run(); r.text = english
    r.font.size = Pt(12.5); r.font.bold = True; r.font.color.rgb = TEAL_D
    p2 = tf.add_paragraph(); p2.line_spacing = 1.08
    r2 = p2.add_run(); r2.text = text
    r2.font.size = Pt(11.5); r2.font.color.rgb = INK
box(s, "المساعد بالعربي  -  a local assistant answers Arabic questions and draws the answer on the map. It uses 17 read-only MCP tools.",
    0.85, 4.3, 11.5, 0.7, fill=TINT, line=None, size=12.5, ink=TEAL_D, align=PP_ALIGN.LEFT)
box(s, "The structural plan layer is available on every screen. The checkbox sits in the same layer panel.",
    0.85, 5.2, 11.5, 0.7, fill=None, line=None, size=12, ink=SOFT, align=PP_ALIGN.LEFT)
box(s, "The plan is context. The bins, the routes and the numbers come from the project data, not from the plan.",
    0.85, 5.95, 11.5, 0.65, fill=None, line=None, size=12, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 13. data pipeline
s = slide()
head(s, "Part 2  -  workflow 4", "Data pipeline", "Scripts make the files. The build packs the app.")
box(s, "rebuild-sites.py\n250 sites", 0.85, 1.8, 2.6, 0.9, fill=TINT, size=12.5, bold=True)
box(s, "rebuild-routes.mjs\n47 trips, 250 stops", 0.85, 2.95, 2.6, 0.9, fill=TINT, size=12.5, bold=True)
box(s, "fetch-structural-plan.py\n2,945 plan zones", 0.85, 4.1, 2.6, 0.9, fill=TINT, size=12.5, bold=True)
box(s, "data/*.json", 4.3, 2.6, 2.2, 0.95, fill=TEAL, ink=WHITE, size=13, bold=True)
box(s, "npm run build\nesbuild + style.css", 7.2, 2.6, 2.6, 0.95, fill=TINT, size=12.5, bold=True)
box(s, "dist/\nsrc.js, src.css, index.html", 10.3, 2.6, 2.15, 0.95, fill=TINT, size=12, bold=True)
arrow(s, 3.5, 2.25, 4.2, 2.8, color=TEAL)
arrow(s, 3.5, 3.4, 4.2, 3.07, color=TEAL)
arrow(s, 3.5, 4.55, 4.2, 3.4, color=TEAL)
arrow(s, 6.55, 3.07, 7.1, 3.07, color=TEAL)
arrow(s, 9.85, 3.07, 10.2, 3.07, color=TEAL)
box(s, "npm start  ->  node server.mjs  ->  http://127.0.0.1:4173", 4.3, 4.1, 8.15, 0.6,
    fill=RGBColor(0x12, 0x1E, 0x1B), ink=WHITE, size=12.5, bold=False)
bullets(s, [
    ("Order matters.", "Site allocation first, then routes, then the build."),
    ("State is a file.", "Stop status is saved in runtime/progress-<plan>.json, not in a database."),
    ("The plan layer is independent.", "It needs no build step. Drop or download the file, restart nothing."),
], 0.85, 5.15, 11.5, 1.7, size=13, gap=10)

# ---------------------------------------------------------------- 14. request flow
s = slide()
head(s, "Part 2  -  workflow 5", "One request, end to end", "Example: the user asks for the route of area 7.")
box(s, "Browser\ndist/src.js (React)", 0.85, 2.0, 2.5, 0.95, fill=TINT, size=12.5, bold=True)
box(s, "server.mjs\n/api/area-route", 4.0, 2.0, 2.5, 0.95, fill=TINT, size=12.5, bold=True)
box(s, "zones.mjs\nareas, route, disposal", 7.15, 2.0, 2.6, 0.95, fill=TINT, size=12.5, bold=True)
box(s, "SVG map\nroute + cards", 10.4, 2.0, 2.05, 0.95, fill=TEAL, ink=WHITE, sub_ink=WHITE, size=12.5, bold=True)
arrow(s, 3.4, 2.47, 3.9, 2.47, color=TEAL)
arrow(s, 6.55, 2.47, 7.05, 2.47, color=TEAL)
arrow(s, 9.8, 2.47, 10.3, 2.47, color=TEAL)
box(s, "The same server hosts the assistant. It talks to Ollama on 127.0.0.1:11434 and to the MCP server over stdio.",
    0.85, 3.3, 11.6, 0.7, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)
rows = [
    ["Step", "What happens"],
    ["1  Click", "The user picks area 7. The browser sends GET /api/area-route?area=7."],
    ["2  Server", "server.mjs reads the query, calls areaRoute() in zones.mjs."],
    ["3  Compute", "Road distances, nearest neighbour order, narrow-street weights, shift minutes."],
    ["4  Answer", "JSON with geometry, km, minutes, containers, trips, truck capacity."],
    ["5  Draw", "React writes the SVG path and the cards. The plan layer, if on, stays under the route."],
]
table(s, rows, 0.85, 4.2, 11.6, [1.8, 9.8], row_h=0.42, size=11.5)

# ---------------------------------------------------------------- 15. API table
s = slide()
head(s, "Part 2  -  workflow 6", "HTTP endpoints of the local server", "All are GET except progress and the assistant.")
rows = [
    ["Endpoint", "Returns"],
    ["/api/structural-plan", "The 2,945 approved plan zones (GeoJSON features)"],
    ["/api/areas", "Service areas: containers, kg, minutes, trips, trucks"],
    ["/api/area-route?area=7&count=12", "Collection route of one area, with geometry"],
    ["/api/area-disposal?area=7&to=transfer", "Route from the area to Al-Sairafi or the landfill"],
    ["/api/shortest-path?startLon=&startLat=&endLon=&endLat=", "Shortest road path between two points"],
    ["/api/street-to-area, /api/nearest-node, /api/route-between", "Helpers for the same routing"],
    ["/api/verify-route", "Check of every link between two stops"],
    ["/api/progress  (PATCH)", "Stop status: done, blocked, open"],
    ["/api/assistant  (POST)", "Arabic answer from the local model, plus the map result"],
]
table(s, rows, 0.85, 1.65, 11.6, [5.4, 6.2], row_h=0.435, size=11.5)

# ---------------------------------------------------------------- 16. new device
s = slide()
head(s, "Part 3  -  a new device", "What you need on a new computer", "No database, no API key, no cloud account.")
rows = [
    ["Need", "Version", "Why"],
    ["Node.js", "22 or newer", "Runs the server and the build. npm comes with it."],
    ["npm packages", "from package.json", "React 19 and esbuild. One install."],
    ["Python", "3.10 or newer", "Optional. Only for the data scripts."],
    ["Ollama", "current", "Optional. Only for the Arabic assistant."],
    ["qwen3:4b model", "4 GB download", "Optional. Default model of the assistant."],
    ["Disk", "about 1 GB", "Code, data, build, model files."],
    ["Network", "localhost", "The server listens on 127.0.0.1 only."],
]
table(s, rows, 0.85, 1.7, 11.6, [2.6, 2.6, 6.4], row_h=0.46, size=12)
box(s, "The two Python scripts use only the standard library. No pip install is needed for the plan download.",
    0.85, 5.55, 11.6, 0.6, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)
box(s, "Keep the data/ folder with the code. Without it the map has no layers.",
    0.85, 6.25, 11.6, 0.5, fill=None, line=None, size=11.5, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 17. setup steps
s = slide()
head(s, "Part 3  -  a new device", "Setup steps", "Open a terminal in the project folder. Run the steps in order.")
code(s, [
    "# 1  get the code",
    "git clone <repo-url> nablus-bin    # or copy the folder",
    "cd nablus-bin",
    "",
    "# 2  check Node.js",
    "node -v            # 22 or newer",
    "",
    "# 3  install packages",
    "npm install",
    "",
    "# 4  start the app",
    "npm start          # prints http://127.0.0.1:4173",
], 0.85, 1.7, 6.3, 4.15)
bullets(s, [
    ("Open the app.", "http://127.0.0.1:4173 in a browser."),
    ("Rebuild the map after code changes.", "npm run build"),
    ("Change the port.", "PORT=5000 npm start"),
    ("Refresh the plan data.", "python tools/fetch-structural-plan.py"),
    ("Add the assistant.", "Install Ollama, then ollama pull qwen3:4b, then npm start again."),
], 7.5, 1.75, 5.1, 4.0, size=12.5, gap=13)
box(s, "npm install is needed once per device. npm start is needed every time you use the app.",
    0.85, 6.1, 11.6, 0.6, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 18. env vars
s = slide()
head(s, "Part 3  -  a new device", "Optional settings", "Set them in the shell before npm start. All have defaults.")
rows = [
    ["Variable", "Default", "Effect"],
    ["PORT", "4173", "Port of the local server"],
    ["PROGRESS_FILE", "runtime/progress-<plan>.json", "Where stop status is saved"],
    ["OLLAMA_MODEL", "qwen3:4b", "Model used by the Arabic assistant"],
    ["REGIONAL_ROUTER_URL", "not set", "OSRM server for transfer routes"],
    ["ROUTING_PROFILE", "driving", "Profile name on that server"],
    ["TRANSFER_ENTRANCE", "published point", "Truck gate of Al-Sairafi station (lon,lat)"],
    ["LANDFILL_ENTRANCE", "published point", "Truck gate of Zahrat al-Finjan landfill (lon,lat)"],
]
table(s, rows, 0.85, 1.7, 11.6, [3.2, 3.4, 5.0], row_h=0.47, size=12)
box(s, "The two entrance points are approximate. Fix them before the team trusts a disposal route.",
    0.85, 5.7, 11.6, 0.6, fill=None, line=None, size=12, ink=AMBER, align=PP_ALIGN.LEFT)
box(s, "No secret keys are needed. Keep it that way: do not add keys to the repo or to the deck.",
    0.85, 6.3, 11.6, 0.5, fill=None, line=None, size=11.5, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 19. checks
s = slide()
head(s, "Part 3  -  a new device", "Checks after setup", "If all six pass, the device is ready.")
bullets(s, [
    ("The page opens.", "http://127.0.0.1:4173 shows the map and the four tabs."),
    ("The data answers.", "GET /api/areas returns 21 areas on this data."),
    ("The plan layer works.", "Check المخطط الهيكلي in طبقات الخريطة. Coloured zones appear."),
    ("A click gives details.", "A zone shows its name, area in دونم, and year 2013."),
    ("The build passes.", "npm run build prints dist/src.js and dist/src.css, with no error."),
    ("The assistant answers.", "If Ollama runs: ask «تحقق من مسار الشاحنة 7» and read the answer."),
], 0.85, 1.7, 6.4, 4.4, size=12.5, gap=12, numbered=True)
rows = [
    ["Symptom", "First check"],
    ["Port already in use", "Another npm start runs. Use PORT=5000."],
    ["Empty map", "data/ folder missing or build not run."],
    ["Plan layer empty", "data/structural_plan.json missing. Run the fetch script."],
    ["Assistant error", "Ollama not running: ollama serve, or open the app."],
]
table(s, rows, 7.5, 1.75, 5.1, [2.2, 2.9], row_h=0.6, size=10.5)

# ---------------------------------------------------------------- 20. closing
s = slide()
head(s, "Summary", "Three things to keep")
items = [
    ("The source is public.", "GeoMOLG, Ministry of Local Government. Layer: approved structural plans, coloured."),
    ("The layer is data.", "One file and one endpoint. Replace the file to update the plan."),
    ("Setup is short.", "Node.js 22, npm install, npm start. Python and Ollama are optional."),
]
for i, (title, text) in enumerate(items):
    y = 1.75 + i * 1.25
    box(s, title, 0.85, y, 3.4, 0.9, fill=TEAL, ink=WHITE, size=13, bold=True)
    tb = s.shapes.add_textbox(Inches(4.5), Inches(y + 0.08), Inches(8.0), Inches(0.75))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    p = tf.paragraphs[0]
    p.line_spacing = 1.1
    r = p.add_run(); r.text = text
    r.font.size = Pt(13); r.font.color.rgb = INK
box(s, "Files: data/structural_plan.json  -  tools/fetch-structural-plan.py  -  /api/structural-plan  -  RUN.md",
    0.85, 5.6, 11.6, 0.6, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)
box(s, "Source and credit: GeoMOLG geoportal, Palestinian Ministry of Local Government, geomolg.ps",
    0.85, 6.3, 11.6, 0.5, fill=None, line=None, size=11.5, ink=SOFT, align=PP_ALIGN.LEFT)

prs.save(OUT)
print("slides:", page["n"])
print("wrote:", OUT.name, round(OUT.stat().st_size / 1024), "KB")
