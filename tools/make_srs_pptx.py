"""Build the software requirements specification deck for Nablus Bin.

Run: python tools/make_srs_pptx.py
Output: Nablus-Bin-SRS.pptx in the project folder.
"""
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.oxml.ns import qn

INK = RGBColor(0x1B, 0x24, 0x21)
SOFT = RGBColor(0x5B, 0x6B, 0x66)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
TEAL_D = RGBColor(0x0B, 0x4F, 0x4A)
RUST = RGBColor(0xB4, 0x47, 0x2B)
TINT = RGBColor(0xEE, 0xF4, 0xF2)
TINT2 = RGBColor(0xDF, 0xEA, 0xE7)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
PAPER = RGBColor(0xFA, 0xFB, 0xFA)
AMBER = RGBColor(0xB4, 0x53, 0x09)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]

FOOT = "Nablus Bin - Software Requirements Specification"
page = {"n": 0}


def slide(footer=True):
    s = prs.slides.add_slide(BLANK)
    page["n"] += 1
    if footer:
        tb = s.shapes.add_textbox(Inches(0.7), Inches(6.95), Inches(9), Inches(0.3))
        p = tb.text_frame.paragraphs[0]
        r = p.add_run()
        r.text = FOOT
        r.font.size = Pt(9)
        r.font.color.rgb = SOFT
        tb.text_frame.margin_left = 0
        num = s.shapes.add_textbox(Inches(11.9), Inches(6.95), Inches(0.75), Inches(0.3))
        p2 = num.text_frame.paragraphs[0]
        p2.alignment = PP_ALIGN.RIGHT
        r2 = p2.add_run()
        r2.text = str(page["n"])
        r2.font.size = Pt(9)
        r2.font.color.rgb = SOFT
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
        u = s.shapes.add_textbox(Inches(0.98), Inches(1.26), Inches(11.5), Inches(0.3))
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
        radius=0.06, align=PP_ALIGN.CENTER, dash=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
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
        r.font.color.rgb = ink if i == 0 else SOFT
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


def lab(s, text, x, y, w=3.0, size=13, ink=TEAL_D):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(0.32))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run(); r.text = text
    r.font.size = Pt(size); r.font.bold = True; r.font.color.rgb = ink
    return tb


def tag(s, text, x, y, w, size=10, fill=None, ink=TEAL):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(0.3))
    p = tb.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = text; r.font.size = Pt(size); r.font.color.rgb = ink
    r.font.bold = True
    return tb


def table(s, rows, x, y, w, cols, row_h=0.4, size=11.5, header=True, first_w=None):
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
            cell.margin_top = Inches(0.03); cell.margin_bottom = Inches(0.03)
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
    return tbl


# ---------------------------------------------------------------- 1. cover
s = slide(footer=False)
band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.28))
band.fill.solid(); band.fill.fore_color.rgb = TEAL_D; band.line.fill.background(); band.shadow.inherit = False
k = s.shapes.add_textbox(Inches(0.9), Inches(1.15), Inches(11), Inches(0.3))
p = k.text_frame.paragraphs[0]
r = p.add_run(); r.text = "SOFTWARE REQUIREMENTS SPECIFICATION"
r.font.size = Pt(12); r.font.bold = True; r.font.color.rgb = TEAL
t = s.shapes.add_textbox(Inches(0.9), Inches(1.55), Inches(11.2), Inches(1.9))
tf = t.text_frame
r = tf.paragraphs[0].add_run(); r.text = "Nablus Bin"
r.font.size = Pt(58); r.font.bold = True; r.font.color.rgb = INK
p = tf.add_paragraph()
r = p.add_run(); r.text = "Waste collection planning and live route map"
r.font.size = Pt(24); r.font.color.rgb = TEAL_D
u = s.shapes.add_textbox(Inches(0.9), Inches(3.55), Inches(10.6), Inches(0.5))
p = u.text_frame.paragraphs[0]
r = p.add_run(); r.text = "Version 1.0  -  December 2026  -  Web application for Nablus Municipality"
r.font.size = Pt(13); r.font.color.rgb = SOFT

cards = [
    ("47 planned trips", "250 stops, 180.5 km of planned route"),
    ("3,322 containers", "215,979 people served by estimate"),
    ("17 assistant tools", "Arabic questions answer on the map"),
]
for i, (big, small) in enumerate(cards):
    x = 0.9 + i * 3.95
    box(s, "", x, 4.45, 3.55, 1.35, fill=TINT, line=None)
    tb = s.shapes.add_textbox(Inches(x + 0.22), Inches(4.62), Inches(3.1), Inches(0.4))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run(); r.text = big; r.font.size = Pt(19); r.font.bold = True; r.font.color.rgb = TEAL_D
    tb2 = s.shapes.add_textbox(Inches(x + 0.22), Inches(5.06), Inches(3.15), Inches(0.6))
    p = tb2.text_frame.paragraphs[0]
    p.line_spacing = 1.1
    r = p.add_run(); r.text = small; r.font.size = Pt(11); r.font.color.rgb = SOFT

note = s.shapes.add_textbox(Inches(0.9), Inches(6.45), Inches(11.4), Inches(0.4))
p = note.text_frame.paragraphs[0]
r = p.add_run(); r.text = "All figures in this document come from the current project data and code. Estimates are marked as estimates."
r.font.size = Pt(10); r.font.color.rgb = SOFT

# ---------------------------------------------------------------- 2. contents
s = slide()
head(s, "Contents", "What this document covers")
left = [
    ("Purpose and scope", "why the system exists, what it must do"),
    ("Stakeholders", "who uses it, who pays, who supplies data"),
    ("Functional requirements", "18 numbered requirements in 7 groups"),
    ("Diagrams", "context, architecture, use cases, data, sequence, state"),
    ("Interfaces and data", "API endpoints, MCP tools, layers"),
    ("Constraints and risks", "what limits the system today"),
]
right = [
    ("Traceability", "requirement to module and to API"),
    ("Numbers", "plan figures used in the design"),
    ("Open items", "what the team must decide next"),
]
bullets(s, left, 0.85, 1.6, 6.4, 4.6, size=15, gap=14)
bullets(s, right, 7.4, 1.6, 5.0, 3.0, size=15, gap=14)
box(s, "Read the requirement groups first. The diagrams repeat the same content in picture form.",
    0.85, 5.55, 11.6, 0.85, fill=TINT, line=None, size=13, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 3. purpose and scope
s = slide()
head(s, "Scope", "Purpose of the system")
bullets(s, [
    ("Plan.", "Choose bin sites, group the city into service areas, and build collection routes."),
    ("Operate.", "Give the driver the ordered stops of one trip, and record what was collected."),
    ("Watch.", "Show the supervisor what is done, blocked, or still waiting."),
    ("Explain.", "Answer Arabic questions about the plan and draw the answer on the map."),
    ("Report.", "Give the department trip count, distance, and the trucks a shift needs."),
], 0.85, 1.6, 6.2, 4.8, size=15, gap=16)

box(s, "", 7.5, 1.55, 5.0, 2.25, fill=TINT, line=None)
lab(s, "In scope", 7.78, 1.72)
bullets(s, [
    "Nablus city boundary only.",
    "Web map, planning screens, driver list, supervisor list.",
    "Local progress file for stop status.",
    "Route calculation on the project road network.",
], 7.8, 2.15, 4.45, 1.5, size=11.5, gap=4)
box(s, "", 7.5, 4.0, 5.0, 2.3, fill=RGBColor(0xFA, 0xF0, 0xEE), line=None)
lab(s, "Out of scope", 7.78, 4.17, ink=RUST)
bullets(s, [
    "Truck hardware and GPS devices.",
    "Weighing at the landfill.",
    "Billing, payroll, and citizen mobile app.",
    "Public hosting, login, and user roles.",
], 7.8, 4.6, 4.45, 1.5, size=11.5, gap=4)

# ---------------------------------------------------------------- 4. product overview
s = slide()
head(s, "Overview", "How a user moves through the product", "Four tabs share one map. The right panel changes with the tab.")
steps = [
    ("1. Planning", "Bin sites, coverage\ncomparison, service areas"),
    ("2. Area route", "Route of one area,\nstart, stops, end"),
    ("3. Driver", "One truck, one trip,\nnext stop, status buttons"),
    ("4. Supervisor", "All recorded stops,\ndone, blocked, waiting"),
]
for i, (t1, t2) in enumerate(steps):
    x = 0.85 + i * 3.12
    box(s, t1 + "\n" + t2, x, 1.75, 2.75, 1.5, fill=WHITE, line=TEAL, size=14, bold=True)
    if i < 3:
        arrow(s, x + 2.8, 2.5, x + 3.05, 2.5, head=True)
box(s, "One operation on every screen: choose an area, a truck, or a stop, and the map redraws and zooms to it.",
    0.85, 3.62, 11.6, 0.75, fill=TINT, line=None, size=13, ink=TEAL_D, align=PP_ALIGN.LEFT)
bullets(s, [
    ("Map first.", "Ten layers can be switched on and off from the layer panel. The panel starts closed, so the map stays clean."),
    ("One click, one answer.", "A click on a container, a stop, or an area opens a small card with its numbers."),
    ("Same data, many views.", "The driver list, the supervisor list, and the assistant read the same plan and the same progress file."),
], 0.85, 4.55, 11.6, 2.0, size=14, gap=11)

# ---------------------------------------------------------------- 5-6. stakeholders
s = slide()
head(s, "Stakeholders", "Who uses the system", "Operational users first. Each row names the main need and where the need is met.")
rows = [
    ["Stakeholder", "Type", "Main need", "Touch point"],
    ["Collection driver", "Primary user", "Know the next stop and the road to it", "Driver tab, map, stop list"],
    ["Field supervisor", "Primary user", "See done, blocked, and waiting stops", "Supervisor tab"],
    ["Waste department manager", "Owner", "Trip count, distance, fleet size, coverage", "Planning tab, assistant"],
    ["Dispatch officer", "Primary user", "Fit the planned trips into a shift and a fleet", "Fleet scheduling, assistant"],
    ["GIS / planning engineer", "Primary user", "Areas, coverage, road network, rebuild", "Area tools, data scripts"],
    ["IT administrator", "Support", "Install, set port, back up progress", "Server, RUN.md, env vars"],
]
table(s, rows, 0.75, 1.62, 11.85, [2.4, 1.5, 4.2, 3.0], row_h=0.62, size=12)

s = slide()
head(s, "Stakeholders", "Partners, data suppliers, and indirect users")
rows = [
    ["Stakeholder", "Type", "Main need", "Touch point"],
    ["Sayrafi transfer station", "Partner", "Know the load and time of arrival", "Disposal route, km and minutes"],
    ["Zahrat al-Finjan landfill", "Partner", "Receive the transferred waste", "Transfer tab"],
    ["Nablus residents", "Beneficiary", "A container near home, no overflow", "Service quality, container sites"],
    ["Municipality council", "Oversight", "Service figures and cost of the plan", "Summary metrics"],
    ["OpenStreetMap", "Data source", "Correct attribution, stable tiles", "Map background, roads, tags"],
    ["Municipal GIS data", "Data source", "Layers stay correct after a rebuild", "nablus.gpkg, data/*.json"],
    ["Developer / maintainer", "Support", "Clear modules, one build command", "Source files, npm scripts"],
]
table(s, rows, 0.75, 1.62, 11.85, [2.4, 1.5, 4.2, 3.0], row_h=0.6, size=12)

# ---------------------------------------------------------------- 7. stakeholder map
s = slide()
head(s, "Stakeholders", "Stakeholder map", "Close to the product in the middle. Far from it at the edge.")
cols = [
    (0.85, "Core team", TEAL_D, [
        "Waste department manager (owner)",
        "GIS / planning engineer",
        "Developer / maintainer",
    ]),
    (4.75, "Operational users", TEAL, [
        "Collection driver",
        "Field supervisor",
        "Dispatch officer",
        "IT administrator",
    ]),
    (8.65, "Partners, data, oversight", RUST, [
        "Sayrafi transfer station",
        "Zahrat al-Finjan landfill",
        "Nablus residents",
        "Municipality council",
        "OpenStreetMap",
        "Municipal GIS data",
        "Ollama language model",
    ]),
]
for x, name, colour, people in cols:
    h = 0.5 + 0.4 * len(people)
    box(s, name, x, 1.6, 3.5, 0.55, fill=colour, line=None, size=12.5, bold=True, ink=WHITE)
    box(s, "", x, 2.2, 3.5, h + 0.35, fill=TINT if colour is not RUST else RGBColor(0xFA, 0xF0, 0xEE), line=None)
    bullets(s, people, x + 0.25, 2.45, 3.05, h, size=11.5, gap=9, color=INK)
arrow(s, 4.42, 3.2, 4.68, 3.2, width=1.4)
arrow(s, 8.32, 3.2, 8.58, 3.2, width=1.4)
box(s, "Influence flows outward: the core team builds what the operational users need, and both depend on partners and data.",
    0.85, 6.35, 11.3, 0.45, fill=None, line=None, size=10.5, ink=SOFT, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 8. context diagram
s = slide()
head(s, "Diagram 1", "System context diagram", "The system in the middle. External people and services around it.")
box(s, "Nablus Bin\nweb application\nbrowser + local server", 4.75, 2.9, 3.5, 1.7, fill=TEAL_D, line=None, size=15, bold=True, ink=WHITE)
left = [("Collection driver", 1.55), ("Field supervisor", 3.05), ("Planner / GIS", 4.55)]
for label, y in left:
    box(s, label, 1.05, y, 2.0, 0.6, fill=WHITE, size=12)
    arrow(s, 3.1, y + 0.3, 4.7, min(max(y + 0.3, 3.05), 4.55), width=1.1)
right = [("OpenStreetMap tile server", 1.35), ("Local language model (Ollama)", 2.75),
         ("External MCP client", 4.15), ("Project data files (GeoJSON)", 5.55)]
for label, y in right:
    box(s, label, 9.85, y, 2.9, 0.62, fill=WHITE, size=11.5)
    arrow(s, 8.3, min(max(y + 0.31, 3.05), 4.55), 9.8, y + 0.31, width=1.1)
bullets(s, [
    "Drivers and supervisors send stop status. The server keeps it in one progress file.",
    "The browser reads map tiles and shows the streets under the drawn route.",
], 0.85, 6.15, 6.4, 0.8, size=10.5, gap=4)
box(s, "Boundary: one local Node process on port 4173. No internet account and no login.",
    0.85, 5.4, 6.4, 0.6, fill=TINT, line=None, size=11, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 9. requirement groups
s = slide()
head(s, "Requirements", "Seven functional groups", "18 requirements, each with a number for change control.")
groups = [
    ("FR-1 Map and layers", "3 requirements", "See the city, switch layers, read a feature"),
    ("FR-2 Plan and coverage", "2 requirements", "Bin sites, 150 m coverage, comparison"),
    ("FR-3 Service areas", "3 requirements", "Divide the city, numbers per area, area route"),
    ("FR-4 Route and tracking", "4 requirements", "Arrow route, start and end, step by step demo"),
    ("FR-5 Field progress", "3 requirements", "Next stop, status, supervisor list"),
    ("FR-6 Disposal and paths", "3 requirements", "Transfer, landfill, shortest path from a point"),
    ("FR-7 Assistant and fleet", "2 requirements", "Arabic questions, trip scheduling"),
]
y = 1.62
for name, count, text in groups:
    box(s, name, 0.85, y, 2.9, 0.56, fill=TINT, line=None, size=12.5, bold=True, ink=TEAL_D, align=PP_ALIGN.LEFT)
    box(s, count, 3.9, y, 1.35, 0.56, fill=WHITE, line=TINT2, size=10.5, ink=SOFT)
    box(s, text, 5.4, y, 6.9, 0.56, fill=WHITE, line=None, size=12, align=PP_ALIGN.LEFT)
    y += 0.68

# ---------------------------------------------------------------- 10. FR detail 1
s = slide()
head(s, "Requirements", "FR-1 to FR-5: map, plan, areas, tracking")
rows = [
    ["ID", "Requirement", "Acceptance check"],
    ["FR-01", "Show ten map layers: boundary, population, roads, sites, route, stops, calculated path, destinations, areas, area route.", "Each layer can be hidden and shown again from the layer panel."],
    ["FR-02", "Pan, zoom in, zoom out, and reset the map. A click on a feature opens a card with its numbers.", "Card shows a name and at least one number for every layer."],
    ["FR-03", "Compare two counts of proposed sites at 150 m on the project road network.", "Percent coverage and the difference in points are shown."],
    ["FR-04", "Divide the city into 2 to 60 service areas. Areas cover the whole boundary with no gaps.", "Sum of area polygons equals the city boundary area."],
    ["FR-05", "Show the collection route of one area with distance, driving minutes, collection minutes, and trucks.", "Numbers match GET /api/area-route for the same area."],
]
table(s, rows, 0.75, 1.6, 11.85, [0.75, 5.9, 5.2], row_h=0.86, size=11.5)

s = slide()
head(s, "Requirements", "FR-6 to FR-9: route drawing and the tracking demo")
rows = [
    ["ID", "Requirement", "Acceptance check"],
    ["FR-06", "Draw the area route as a thin line with direction arrows. Keep the drawing light on the map.", "Line is 1.2 px, arrows 0.5 px stroke, 54 arrows for area 7."],
    ["FR-07", "Mark the start in green and the last stop in red, with labels and a legend.", "Labels read start and last stop. A loop route marks the last stop, not the depot again."],
    ["FR-08", "Step through the route: Previous and Next move a truck dot stop by stop.", "Label counts stops, camera follows the dot, passed pieces become thicker."],
    ["FR-09", "Show a progress panel on the map without covering the info card or the layer button.", "Panel sits left of the map, under the zoom buttons."],
]
table(s, rows, 0.75, 1.6, 11.85, [0.75, 5.9, 5.2], row_h=1.0, size=11.5)
box(s, "Demo rule: one click is one stop. A stop can hold several containers.",
    0.75, 6.0, 11.85, 0.55, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 12. FR detail 3
s = slide()
head(s, "Requirements", "FR-10 to FR-18: field work, disposal, assistant")
rows = [
    ["ID", "Requirement", "Acceptance check"],
    ["FR-10", "Show the next stop of the trip and the stops after it.", "Next stop is the first stop with no status."],
    ["FR-11", "Record done, blocked, or reopen for a stop. All open browsers see the change.", "Change appears within 5 seconds on another tab."],
    ["FR-12", "Verify directed road connectivity from the depot through the stops of a trip.", "Each gap is listed with its two stop numbers."],
    ["FR-13", "Compute the disposal route from the area or from the driver location to Sayrafi, then to the landfill.", "Distance and minutes are shown. A missing road link is reported, not hidden."],
    ["FR-14", "Pick a start point on the map or a street name, then compute the shortest path to an area.", "Path follows the road graph in the direction of travel."],
    ["FR-15", "Answer an Arabic question and draw the result on the map.", "Answer text plus the matching layer or line."],
    ["FR-16", "Schedule the planned trips over a fleet for one shift and list the trips that do not fit.", "Minutes per trip use 3 min per km, 1 min per stop, 2 min per bin."],
    ["FR-17", "Avoid narrow streets and traffic lights when a wider road exists.", "Narrow links and traffic lights are counted per route."],
    ["FR-18", "Read project layers and their fields through one catalogue tool.", "Every layer has a name, fields, and a feature count."],
]
table(s, rows, 0.75, 1.55, 11.85, [0.72, 5.6, 5.5], row_h=0.53, size=10.5)

# ---------------------------------------------------------------- 13. NFR
s = slide()
head(s, "Requirements", "Non-functional requirements", "How well the system must work, not what it does.")
rows = [
    ["ID", "Quality", "Requirement"],
    ["NFR-01", "Speed", "Map redraw after a click feels instant with 3,322 containers. Route calls answer in about a second on the local machine."],
    ["NFR-02", "Availability", "One local server. Planning and driver screens work without internet. Map tiles and the assistant need local services."],
    ["NFR-03", "Security", "Server listens on 127.0.0.1 only. There is no login today. A login and user roles are required before remote use."],
    ["NFR-04", "Usability", "Arabic right-to-left interface. One map, one side panel, clear labels, no training longer than one page."],
    ["NFR-05", "Portability", "Node.js 22 or newer, Windows and Linux. Data stays in JSON files. One command builds the client."],
    ["NFR-06", "Maintainability", "Plain ES modules, no server framework, no database. Each module has one job and a named export."],
    ["NFR-07", "Data quality", "Estimated values carry the word estimate in the interface. Approximate coordinates are labelled."],
    ["NFR-08", "Privacy", "No personal data. Population figures are grid estimates, not addresses."],
]
table(s, rows, 0.75, 1.6, 11.85, [0.85, 1.45, 9.4], row_h=0.6, size=11.5)

# ---------------------------------------------------------------- 14. architecture
s = slide()
head(s, "Diagram 2", "System architecture", "One browser app, one server process, plain data files.")
box(s, "Browser single-page app  -  React 19, src.jsx\nmap (SVG) | layers | panels | tracking controls", 1.2, 1.55, 9.4, 0.85,
    fill=TEAL_D, line=None, size=13, bold=True, ink=WHITE)
arrow(s, 5.9, 2.42, 5.9, 2.75)
box(s, "HTTP API  -  server.mjs  -  node:http on port 4173\nGET /api/*  |  POST /api/assistant  |  PATCH /api/progress  |  static dist/",
    1.2, 2.78, 9.4, 0.85, fill=WHITE, line=TEAL, size=12.5, bold=True)
arrow(s, 5.9, 3.65, 5.9, 3.98)
for i, (name, sub) in enumerate([
    ("domain.mjs", "tool list,\norchestration"),
    ("zones.mjs", "areas, area\nroute, order"),
    ("local-routing.mjs", "shortest road,\nweights, gaps"),
    ("operations.mjs", "shift model,\nstop status"),
    ("progress.mjs", "read and write\nprogress file"),
]):
    x = 1.05 + i * 2.02
    box(s, name + "\n" + sub, x, 4.0, 1.86, 1.0, fill=TINT, size=11, bold=True)
    arrow(s, 5.9, 3.98, x + 0.93, 3.98, head=False)
    arrow(s, x + 0.93, 4.42, x + 0.93, 3.98, head=False)
arrow(s, 5.9, 5.0, 5.9, 5.3)
box(s, "Data layer  -  data/*.json  (GeoJSON layers, drive graph, streets, narrow-road and traffic-light flags)",
    1.2, 5.32, 9.4, 0.7, fill=WHITE, line=TEAL, size=12, dash=MSO_LINE_DASH_STYLE.DASH)
box(s, "Ollama\nqwen3:4b", 11.15, 1.55, 1.55, 0.85, fill=WHITE, line=RUST, size=11)
box(s, "mcp.mjs\nstdio server", 11.15, 2.95, 1.55, 0.85, fill=WHITE, line=RUST, size=11)
arrow(s, 11.9, 2.93, 11.9, 2.42, head=False)
box(s, "External MCP\nclient", 11.15, 4.3, 1.55, 0.7, fill=TINT, size=9.5)
arrow(s, 11.9, 4.28, 11.9, 3.83, head=False)
arrow(s, 11.12, 3.4, 10.65, 3.4, width=1.1)
tag(s, "tools", 10.35, 3.55, 0.75, size=9, ink=RUST)
bullets(s, ["No database. The plan comes from JSON files at start. Only stop status is written, to one progress file."],
        0.85, 6.2, 11.0, 0.5, size=10.5)

# ---------------------------------------------------------------- 15. components
s = slide()
head(s, "Diagram 2b", "What each module does")
rows = [
    ["File", "Responsibility", "Key exports"],
    ["server.mjs", "Static files, API routes, assistant proxy, progress write", "request handler"],
    ["domain.mjs", "Tool list with JSON schemas, tool dispatch, route verification", "tools, callTool"],
    ["zones.mjs", "Cluster containers, tile the boundary, order stops, area route, disposal", "serviceAreas, areaRoute"],
    ["local-routing.mjs", "Shortest path on the directed road graph with penalties", "shortestRoad, roadDistances"],
    ["operations.mjs", "Shift estimate model, fleet scheduling, daily status", "scheduleTrips, dailyStatus"],
    ["progress.mjs", "Read and write stop status, one file per plan", "getProgress, setProgress"],
    ["mcp.mjs", "Read-only MCP server over stdio for other clients", "tool bridge"],
    ["src.jsx", "Map drawing, panels, tracking demo, assistant form", "App"],
]
table(s, rows, 0.75, 1.6, 11.85, [2.2, 6.7, 2.9], row_h=0.58, size=11.5)

# ---------------------------------------------------------------- 16. use case diagram
s = slide()
head(s, "Diagram 3", "Use case diagram", "Actors on the sides. Use cases inside the boundary box.")
bnd = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(3.3), Inches(1.55), Inches(5.4), Inches(5.45))
bnd.fill.background(); bnd.line.color.rgb = TINT2; bnd.line.width = Pt(1.5)
bnd.shadow.inherit = False
left_uc = [(1.75, "Select truck and trip"), (2.55, "Mark stop done or blocked"),
           (3.35, "Track route step by step"), (4.15, "Verify trip connectivity"),
           (4.95, "Plan sites, compare coverage"), (5.75, "Divide city into areas")]
right_uc = [(2.15, "Show area route"), (2.95, "Shortest path from a point"),
            (3.75, "Disposal route"), (4.55, "Schedule trips to a fleet"),
            (5.35, "Ask the Arabic assistant"), (6.15, "Read layer catalogue")]
for y, label in left_uc:
    box(s, label, 3.55, y, 2.3, 0.6, fill=WHITE, line=TEAL, size=10, shape=MSO_SHAPE.OVAL)
for y, label in right_uc:
    box(s, label, 6.05, y, 2.3, 0.6, fill=WHITE, line=TEAL, size=10, shape=MSO_SHAPE.OVAL)
box(s, "Driver", 1.05, 1.85, 1.4, 0.55, fill=TINT, line=None, size=12, bold=True, shape=MSO_SHAPE.RECTANGLE)
for ty in (1.75, 2.55, 3.35):
    arrow(s, 2.47, 2.12, 3.53, ty + 0.3, width=1, head=False)
box(s, "Supervisor", 1.05, 4.2, 1.4, 0.55, fill=TINT, line=None, size=12, bold=True, shape=MSO_SHAPE.RECTANGLE)
arrow(s, 2.47, 4.47, 3.53, 4.45, width=1, head=False)
box(s, "Planner", 1.05, 5.35, 1.4, 0.55, fill=TINT, line=None, size=12, bold=True, shape=MSO_SHAPE.RECTANGLE)
arrow(s, 2.47, 5.62, 3.53, 5.25, width=1, head=False)
arrow(s, 2.47, 5.62, 3.53, 6.05, width=1, head=False)
box(s, "Dispatcher", 9.3, 3.95, 1.75, 0.55, fill=TINT, line=None, size=11.5, bold=True, shape=MSO_SHAPE.RECTANGLE)
arrow(s, 8.38, 3.75, 9.28, 4.22, width=1, head=False)
arrow(s, 8.38, 4.55, 9.28, 4.28, width=1, head=False)
box(s, "Administrator", 9.3, 5.85, 1.75, 0.55, fill=TINT, line=None, size=11.5, bold=True, shape=MSO_SHAPE.RECTANGLE)
arrow(s, 8.38, 6.15, 9.28, 6.12, width=1, head=False)
box(s, "Manager", 9.3, 2.45, 1.75, 0.55, fill=TINT, line=None, size=11.5, bold=True, shape=MSO_SHAPE.RECTANGLE)
arrow(s, 8.38, 2.45, 9.28, 2.72, width=1, head=False)

# ---------------------------------------------------------------- 17. use cases table
s = slide()
head(s, "Diagram 3b", "Use cases in words")
rows = [
    ["Actor", "Use case", "Goal", "Trigger"],
    ["Driver", "Select truck and trip", "See ordered stops of one trip", "Open the driver tab"],
    ["Driver", "Mark stop done or blocked", "Keep the day record correct", "Press done or blocked"],
    ["Driver", "Shortest path to next stop", "Drive a known road", "Press the next-stop button"],
    ["Supervisor", "Verify trip connectivity", "Find missing road links", "Press check route"],
    ["Planner", "Plan sites, compare coverage", "Choose how many sites to build", "Move the coverage sliders"],
    ["Planner", "Divide city into areas", "Assign a truck to an area", "Press divide the city"],
    ["Planner", "Show area route", "See the truck tour of an area", "Pick an area on the map"],
    ["Dispatcher", "Schedule trips to a fleet", "Know trucks per shift and backlog", "Ask the assistant"],
    ["Any user", "Ask the Arabic assistant", "Get an answer and a drawing", "Type a question"],
]
table(s, rows, 0.75, 1.6, 11.85, [1.6, 4.0, 4.0, 2.3], row_h=0.47, size=11)

# ---------------------------------------------------------------- 18. data model
s = slide()
head(s, "Diagram 4", "Data model", "Layer files, their keys, and the links between them.")
box(s, "allocated_sites\n250 sites\nrank, pop, gain", 0.85, 1.7, 2.2, 1.0, fill=TINT, size=11, bold=True)
box(s, "planned_coverage\n250 rows\nrank, cum_pct", 0.85, 3.0, 2.2, 1.0, fill=TINT, size=11, bold=True)
box(s, "containers\n3,322 rows\nnode, pop, kg_day", 0.85, 4.3, 2.2, 1.0, fill=TINT, size=11, bold=True)
box(s, "planned_routes\n47 trips\ntruck, wave, trip, km, bins", 4.05, 1.7, 2.6, 1.0, fill=WHITE, line=TEAL, size=10.5, bold=True)
box(s, "planned_stops\n250 stops\ntruck, wave, trip, seq, node", 4.05, 3.0, 2.6, 1.0, fill=WHITE, line=TEAL, size=10.5, bold=True)
box(s, "route_stops\none row per container\nnode, bins, kg", 4.05, 4.3, 2.6, 1.0, fill=WHITE, line=TEAL, size=10.5, bold=True)
box(s, "service areas\ncomputed\nid, name, nodes, polygon", 7.3, 1.7, 2.5, 1.0, fill=WHITE, line=RUST, size=10.5, bold=True)
box(s, "progress file\nruntime/progress-<plan>.json\nstop key: truck-wave-trip-seq", 7.3, 3.0, 2.5, 1.0, fill=WHITE, line=RUST, size=10, bold=True)
box(s, "drive graph\nnodes, directed edges\nlength, narrow, light", 7.3, 4.3, 2.5, 1.0, fill=TINT, size=10.5, bold=True)
box(s, "streets\n272 names\nnodes per street", 10.2, 1.7, 2.5, 0.95, fill=TINT, size=10.5, bold=True)
box(s, "avoid-roads\nnarrow links\ntraffic nodes", 10.2, 2.9, 2.5, 0.95, fill=TINT, size=10.5, bold=True)
box(s, "depot\none node\nstart of every trip", 10.2, 4.1, 2.5, 0.95, fill=TINT, size=10.5, bold=True)
arrow(s, 3.1, 2.2, 4.0, 2.2, head=False)
arrow(s, 3.1, 3.0, 4.0, 3.2, head=False)
arrow(s, 3.1, 4.8, 4.0, 4.8, head=False)
arrow(s, 6.7, 2.2, 7.25, 2.2, head=False)
arrow(s, 6.7, 3.5, 7.25, 3.5, head=False)
arrow(s, 6.7, 4.4, 7.25, 4.6, head=False)
arrow(s, 9.85, 4.3, 10.15, 3.9, head=False)
box(s, "Trip key truck-wave-trip joins routes, stops, and progress. Stop key adds seq.",
    0.85, 5.75, 11.85, 0.7, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 19. DFD
s = slide()
head(s, "Diagram 5", "Data flow, level 1", "Six processes, three stores, and the people who start them.")
box(s, "Driver", 0.85, 2.3, 1.2, 0.6, fill=TINT, size=11.5, bold=True, shape=MSO_SHAPE.RECTANGLE)
box(s, "Planner", 0.85, 3.6, 1.2, 0.6, fill=TINT, size=11.5, bold=True, shape=MSO_SHAPE.RECTANGLE)
box(s, "Supervisor", 0.85, 4.9, 1.2, 0.6, fill=TINT, size=11.5, bold=True, shape=MSO_SHAPE.RECTANGLE)
procs = [("P1 Plan sites\nand coverage", 1.55), ("P2 Divide\ncity into areas", 2.65),
         ("P3 Order stops and\nbuild area route", 3.75), ("P4 Record stop\nstatus", 4.85)]
for name, y in procs:
    box(s, name, 3.0, y, 2.5, 0.85, fill=WHITE, line=TEAL, size=11, bold=True, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
box(s, "P5 Verify trip\nconnectivity", 6.0, 1.55, 2.4, 0.85, fill=WHITE, line=TEAL, size=11, bold=True)
box(s, "P6 Answer Arabic\nquestion", 6.0, 3.3, 2.4, 0.85, fill=WHITE, line=TEAL, size=11, bold=True)
box(s, "D1 plan layers\nroutes, stops, sites", 6.0, 4.85, 2.4, 0.8, fill=TINT, size=11, bold=True, dash=MSO_LINE_DASH_STYLE.DASH)
box(s, "D2 progress file\nstop status", 8.9, 4.85, 2.3, 0.8, fill=TINT, size=11, bold=True, dash=MSO_LINE_DASH_STYLE.DASH)
box(s, "D3 road graph\nlinks and nodes", 8.9, 1.55, 2.3, 0.8, fill=TINT, size=11, bold=True, dash=MSO_LINE_DASH_STYLE.DASH)
box(s, "Assistant\nanswer + map layer", 11.4, 3.3, 1.5, 0.85, fill=WHITE, line=RUST, size=10.5, bold=True)
arrow(s, 2.08, 2.9, 2.97, 3.0, width=1.1)
arrow(s, 2.08, 4.2, 2.97, 4.2, width=1.1)
arrow(s, 2.08, 5.2, 2.97, 5.0, width=1.1)
arrow(s, 5.5, 2.2, 5.95, 2.2, width=1.1)
arrow(s, 5.5, 1.95, 5.95, 1.95, width=1.1)
arrow(s, 8.45, 2.0, 8.9, 2.0, width=1.1)
arrow(s, 5.5, 4.9, 7.2, 4.9, width=1.1)
arrow(s, 8.45, 5.25, 8.9, 5.25, width=1.1)
arrow(s, 8.45, 3.7, 11.35, 3.7, width=1.1)
arrow(s, 7.2, 4.83, 7.2, 4.17, width=1.1)
bullets(s, ["P3 reads the road graph and the plan layers. It writes nothing."],
        0.85, 6.15, 9.6, 0.5, size=10.5)

# ---------------------------------------------------------------- 20. sequence status
s = slide()
head(s, "Diagram 6", "Sequence: driver marks a stop", "One write path. The progress file is the only stored state.")
lanes = [("Driver\nbrowser", 1.35), ("server.mjs", 4.55), ("domain.mjs\n+ progress", 7.75), ("progress file", 10.95)]
for label, x in lanes:
    box(s, label, x, 1.55, 2.2, 0.7, fill=TINT, size=11.5, bold=True)
    arrow(s, x + 1.1, 2.28, x + 1.1, 6.0, color=TINT2, width=1, head=False, dash=MSO_LINE_DASH_STYLE.DASH)
msgs = [
    (1.35, 4.55, 2.75, "PATCH /api/progress  {id, status}"),
    (4.55, 7.75, 3.2, "setProgress(id, status)"),
    (7.75, 10.95, 3.65, "write JSON, keep other rows"),
    (10.95, 7.75, 4.1, "file saved", True),
    (7.75, 4.55, 4.55, "full status map", True),
    (4.55, 1.35, 5.0, "200 + status map, panel redraws", True),
    (1.35, 4.55, 5.6, "poll GET /api/progress every 5 s", None, True),
]
for item in msgs:
    a, b, y, text = item[0], item[1], item[2], item[3]
    dashed = len(item) > 4 and item[4]
    rev = len(item) > 5 and item[5]
    if rev:
        arrow(s, a, y, b, y, color=SOFT, width=1, dash=MSO_LINE_DASH_STYLE.DASH)
    else:
        arrow(s, a, y, b, y, width=1.2)
    left = min(a, b) + abs(b - a) / 2 - 1.35
    tag(s, text, left, y - 0.32, 2.7, size=9.5, ink=INK if not rev else SOFT)
box(s, "Failure: a bad status value returns an error and the file does not change.",
    0.85, 6.15, 11.6, 0.55, fill=TINT, line=None, size=11.5, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 21. sequence assistant
s = slide()
head(s, "Diagram 7", "Sequence: Arabic question to the map", "The model picks a tool. The tool result draws the map.")
lanes = [("User", 0.85), ("src.jsx", 3.25), ("server.mjs", 5.65), ("Ollama\nqwen3:4b", 8.05), ("MCP + domain\n17 tools", 10.45)]
for label, x in lanes:
    box(s, label, x, 1.55, 2.0, 0.7, fill=TINT, size=11.5, bold=True)
    arrow(s, x + 1.0, 2.28, x + 1.0, 5.9, color=TINT2, width=1, head=False, dash=MSO_LINE_DASH_STYLE.DASH)
msgs = [
    (0.85, 3.25, 2.8, "type question, press ask"),
    (3.25, 5.65, 3.2, "POST /api/assistant"),
    (5.65, 8.05, 3.6, "chat + tool schemas"),
    (8.05, 10.45, 4.0, "tool call with arguments", False, SOFT),
    (10.45, 8.05, 4.4, "tool result (JSON)", True),
    (8.05, 5.65, 4.9, "answer text + map hint", True),
    (5.65, 3.25, 5.3, "answer + layer to draw", True),
]
for item in msgs:
    a, b, y, text = item[0], item[1], item[2], item[3]
    rev = len(item) > 4 and item[4]
    if rev:
        arrow(s, a, y, b, y, color=SOFT, width=1, dash=MSO_LINE_DASH_STYLE.DASH)
    else:
        arrow(s, a, y, b, y, width=1.2)
    left = min(a, b) + abs(b - a) / 2 - 1.4
    tag(s, text, left, y - 0.32, 2.8, size=9.5, ink=SOFT if rev else INK)
box(s, "Small model risk: a 4-billion-parameter model can choose the wrong tool. Keep questions short and check the drawing.",
    0.85, 6.1, 11.6, 0.6, fill=RGBColor(0xFA, 0xF0, 0xEE), line=None, size=11.5, ink=RUST, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 22. state
s = slide()
head(s, "Diagram 8", "State diagram: one stop", "A stop has one of three states. The driver changes it.")
box(s, "Pending\nno record", 4.3, 3.45, 2.4, 0.9, fill=TINT, size=13, bold=True)
box(s, "Done\ncollected", 4.3, 1.65, 2.4, 0.9, fill=WHITE, line=TEAL, size=13, bold=True, ink=TEAL_D)
box(s, "Blocked\nnot reachable", 4.3, 5.25, 2.4, 0.9, fill=WHITE, line=RUST, size=13, bold=True, ink=RUST)
arrow(s, 5.95, 3.43, 5.95, 2.59, width=1.4)
tag(s, "press done", 6.1, 2.85, 1.6, size=10)
arrow(s, 5.05, 2.59, 5.05, 3.43, width=1.2, color=SOFT)
tag(s, "reopen", 2.55, 2.85, 1.3, size=10, ink=SOFT)
arrow(s, 5.95, 4.37, 5.95, 5.23, width=1.4, color=RUST)
tag(s, "press blocked", 6.1, 4.62, 1.55, size=9.5, ink=RUST)
arrow(s, 5.05, 5.23, 5.05, 4.37, width=1.2, color=SOFT)
tag(s, "reopen", 2.55, 4.62, 1.3, size=10, ink=SOFT)
arrow(s, 6.72, 2.1, 8.15, 2.1, width=1.2, color=SOFT, head=False)
arrow(s, 8.15, 2.1, 8.15, 5.7, width=1.2, color=SOFT, head=False)
arrow(s, 8.15, 5.7, 6.74, 5.7, width=1.2, color=SOFT)
tag(s, "press blocked", 6.85, 3.7, 1.25, size=8.5, ink=SOFT)
box(s, "A stop starts with no record. The driver sets done or blocked, and can reopen it.\nNo state changes without a request. Two tabs can overwrite each other, because the last write wins.",
    8.75, 2.9, 3.75, 1.5, fill=TINT, line=None, size=11, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 23. deployment
s = slide()
head(s, "Diagram 9", "Deployment view")
box(s, "Driver or planner computer\nbrowser at 127.0.0.1:4173", 0.85, 1.6, 3.1, 1.2, fill=WHITE, line=TEAL, size=12, bold=True)
box(s, "Local machine (the same computer)\nNode.js 22+  -  npm start", 5.3, 1.6, 4.0, 1.2, fill=TINT, size=12, bold=True)
box(s, "Internet\nOpenStreetMap tile server", 10.15, 1.6, 2.5, 1.2, fill=WHITE, line=SOFT, size=11, bold=True)
arrow(s, 4.0, 2.2, 5.25, 2.2, width=1.4)
tag(s, "HTTP", 4.25, 1.85, 0.9, size=9.5)
arrow(s, 9.35, 2.2, 10.1, 2.2, width=1.2, dash=MSO_LINE_DASH_STYLE.DASH)
tag(s, "map tiles", 9.15, 1.85, 1.2, size=9.5)
arrow(s, 9.7, 2.2, 9.35, 2.2, width=1.2, dash=MSO_LINE_DASH_STYLE.DASH)
inside = [
    ("server.mjs\nport 4173", 5.35, 3.15), ("mcp.mjs\nstdio", 7.15, 3.15),
    ("Ollama\n127.0.0.1:11434", 8.9, 3.15),
    ("data/*.json", 5.35, 4.35), ("runtime/progress\n-<plan>.json", 7.15, 4.35),
]
for label, x, y in inside:
    box(s, label, x, y, 1.6, 0.8, fill=WHITE, line=TINT2, size=10.5)
box(s, "", 5.3, 3.0, 5.25, 2.4, fill=None, line=TINT2)
arrow(s, 6.75, 2.82, 6.15, 3.12, width=1, head=False)
arrow(s, 6.75, 2.82, 7.95, 3.12, width=1, head=False)
arrow(s, 8.2, 2.82, 9.7, 3.12, width=1, head=False)
box(s, "Optional: regional road server (OSRM)\nfor transfer and landfill routes", 0.85, 3.6, 3.1, 1.0,
    fill=WHITE, line=SOFT, size=11, dash=MSO_LINE_DASH_STYLE.DASH)
arrow(s, 4.0, 4.1, 5.3, 4.1, width=1.1, dash=MSO_LINE_DASH_STYLE.DASH)
tag(s, "REGIONAL_ROUTER_URL", 4.0, 3.72, 2.0, size=9, ink=SOFT)
box(s, "No container, no cloud, no database server. A remote deployment needs hosting, login, and roles.",
    0.85, 5.9, 11.6, 0.65, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 24. API
s = slide()
head(s, "Interfaces", "HTTP API", "Every group below is used by the browser today.")
rows = [
    ["Method and path", "Purpose"],
    ["GET /api/places", "Sayrafi and Zahrat al-Finjan points, with environment override"],
    ["GET /api/areas", "All service areas with polygons and numbers"],
    ["GET /api/area-route?area=&count=", "Route of one area with km, minutes, trips, capacity"],
    ["GET /api/area-disposal?area=&to=", "Road from the last area stop to a disposal place"],
    ["GET /api/local-route?from=&to=", "Shortest road between two nodes"],
    ["GET /api/route-between, /api/shortest-path", "Shortest path between nodes or between two coordinates"],
    ["GET /api/nearest-node, /api/streets, /api/street-to-area", "Snap a point, list 272 street names, path from a street"],
    ["GET /api/verify-route?truck=&wave=&trip=", "Connectivity report with gaps and optional geometry"],
    ["GET /api/progress   PATCH /api/progress", "Read or change stop status"],
    ["POST /api/assistant", "Arabic question, answer text, map hint, verification"],
]
table(s, rows, 0.75, 1.62, 11.85, [4.3, 7.5], row_h=0.45, size=11.5)

# ---------------------------------------------------------------- 25. MCP tools
s = slide()
head(s, "Interfaces", "Assistant tools (MCP)", "17 read-only tools. Each one returns text and a map hint.")
left = [
    ("Plan", "get_container_summary, get_route_summary, get_bin_sites, compare_coverage"),
    ("Trips", "get_truck_route, verify_truck_route, get_daily_status"),
    ("Areas", "get_service_areas, get_trucks_required, get_area_collection_route"),
    ("Routing", "find_shortest_route, shortest_path_from_street_to_area, shortest_path_between_points, nearest_road_node"),
    ("Places and data", "get_disposal_destinations, get_layer_catalogue, schedule_trips"),
]
y = 1.65
for name, tools in left:
    box(s, name, 0.85, y, 1.85, 0.72, fill=TINT, line=None, size=12, bold=True, ink=TEAL_D, align=PP_ALIGN.LEFT)
    box(s, tools, 2.8, y, 9.55, 0.72, fill=WHITE, line=TINT2, size=11, align=PP_ALIGN.LEFT)
    y += 0.84
box(s, "MCP server is read-only. It never writes stop status and never changes the plan.",
    0.85, 5.95, 11.6, 0.6, fill=TINT, line=None, size=12, ink=TEAL_D, align=PP_ALIGN.LEFT)

# ---------------------------------------------------------------- 26. constraints and risks
s = slide()
head(s, "Analysis", "Constraints, assumptions, and risks")
rows = [
    ["Item", "Type", "Effect", "Response"],
    ["No login or user roles", "Constraint", "Anyone who opens the app can change stop status", "Keep local only. Add login before remote use"],
    ["Road network has holes", "Constraint", "Some stop pairs have no link, or a straight line outside the network", "Show the gap in the report, do not hide it"],
    ["Speed and times are estimates", "Assumption", "20 km/h, 3 min per km, 1 min per stop, 2 min per bin", "Label numbers as estimates"],
    ["Small local model", "Risk", "The assistant may pick the wrong tool", "Short questions, show the drawing, allow correction"],
    ["Last write wins", "Risk", "Two browsers can overwrite one stop", "One driver per trip, or add a version check"],
    ["Map tiles need internet", "Dependency", "No street background offline", "Draw roads from the project layer as a fallback"],
    ["Coordinates of disposal places", "Assumption", "Published points are approximate", "Fix the truck entrance before field use"],
]
table(s, rows, 0.75, 1.6, 11.85, [3.1, 1.3, 4.2, 3.3], row_h=0.6, size=11)

# ---------------------------------------------------------------- 27. traceability
s = slide()
head(s, "Traceability", "Requirement to code", "Each requirement maps to one place you can change.")
rows = [
    ["Requirement", "Module or file", "Interface"],
    ["FR-01, FR-02", "src.jsx map and layer panel", "static client"],
    ["FR-03, FR-04", "zones.mjs cluster and tiling", "GET /api/areas"],
    ["FR-05, FR-06, FR-07, FR-08", "zones.mjs areaRoute, src.jsx track panel", "GET /api/area-route"],
    ["FR-09, FR-10, FR-11", "src.jsx driver tab, progress.mjs", "PATCH /api/progress"],
    ["FR-12", "domain.mjs verifyTruckRoute", "GET /api/verify-route"],
    ["FR-13", "zones.mjs areaDisposal, domain.mjs disposalRoute", "GET /api/area-disposal"],
    ["FR-14", "zones.mjs shortest path functions", "GET /api/street-to-area"],
    ["FR-15", "server.mjs assistant route, mcp.mjs", "POST /api/assistant"],
    ["FR-16", "operations.mjs scheduleTrips", "schedule_trips tool"],
    ["FR-17", "local-routing.mjs weights", "inside all routes"],
    ["FR-18", "layer-info.mjs", "get_layer_catalogue tool"],
]
table(s, rows, 0.75, 1.6, 11.85, [4.0, 5.2, 3.4], row_h=0.42, size=11)

# ---------------------------------------------------------------- 28. numbers
s = slide()
head(s, "Appendix", "Plan figures used in this document")
rows = [
    ["Figure", "Value", "Source"],
    ["Planned trips", "47", "planned_routes.json"],
    ["Collection stops", "250", "planned_stops.json"],
    ["Bins in the plan", "1,375", "planned_routes.json"],
    ["Planned distance", "180.48 km", "planned_routes.json"],
    ["Waste in the plan", "228,588.6 kg", "planned_routes.json"],
    ["Container rows", "3,322", "containers.json"],
    ["Population served (estimate)", "215,979", "containers.json"],
    ["Example, 7 areas", "30 trucks per shift, 14,263 minutes", "GET /api/areas?areas=7"],
    ["Example, area 7 route", "38.77 km, 126 stops, 1,814 minutes", "GET /api/area-route?area=7"],
    ["Shift and truck capacity", "480 minutes, 6,000 kg (about 82 bins)", "zones.mjs model"],
]
table(s, rows, 0.75, 1.6, 11.85, [4.4, 4.2, 4.3], row_h=0.45, size=11.5)

# ---------------------------------------------------------------- 29. roadmap
s = slide()
head(s, "Next steps", "What to build or decide next", "Ordered by risk to the service.")
items = [
    ("Now", "Add login and user roles, so drivers can use the app over the network.", "Removes the largest security risk."),
    ("Now", "Store stop status in a database with a version check.", "Stops two browsers overwriting one stop."),
    ("Next", "Measure a real trip: drive time, stop time, unload time.", "Replaces the estimate model with real numbers."),
    ("Next", "Connect a truck-aware regional router for transfer and landfill trips.", "Removes the straight-line last part of the disposal route."),
    ("Later", "Per-container stepping in the tracking demo.", "Shows each container, not each stop."),
    ("Later", "Truck route tracking in the driver tab, with the same dot and buttons.", "Reuses the area route tracking logic."),
]
y = 1.6
for when, text, why in items:
    fill = TINT if when == "Now" else WHITE
    box(s, when, 0.85, y, 1.05, 0.75, fill=TEAL_D if when == "Now" else TINT2, line=None, size=11, bold=True,
        ink=WHITE if when == "Now" else TEAL_D)
    box(s, text + "\n" + why, 2.05, y, 10.4, 0.75, fill=fill, line=TINT2, size=12, bold=True, align=PP_ALIGN.LEFT)
    y += 0.86

# ---------------------------------------------------------------- 30. closing
s = slide(footer=False)
band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.28))
band.fill.solid(); band.fill.fore_color.rgb = TEAL_D; band.line.fill.background(); band.shadow.inherit = False
t = s.shapes.add_textbox(Inches(0.9), Inches(2.0), Inches(11), Inches(1.0))
p = t.text_frame.paragraphs[0]
r = p.add_run(); r.text = "Nablus Bin"
r.font.size = Pt(44); r.font.bold = True; r.font.color.rgb = INK
u = s.shapes.add_textbox(Inches(0.9), Inches(2.95), Inches(11), Inches(0.6))
p = u.text_frame.paragraphs[0]
r = p.add_run(); r.text = "18 functional requirements, 8 quality requirements, 9 diagrams."
r.font.size = Pt(17); r.font.color.rgb = TEAL_D
v = s.shapes.add_textbox(Inches(0.9), Inches(3.7), Inches(11.2), Inches(2.0))
p = v.text_frame.paragraphs[0]
r = p.add_run(); r.text = "Open the source of truth in RUN.md, then read one module for each requirement group:"
r.font.size = Pt(12); r.font.color.rgb = SOFT
bullets(s, [
    "src.jsx  -  map, layers, panels, tracking demo",
    "zones.mjs  -  areas, stop order, area route, disposal",
    "domain.mjs and mcp.mjs  -  tools and the assistant",
    "data/*.json  -  the plan layers and the road graph",
], 0.9, 4.25, 8.0, 1.8, size=12.5, gap=6)

prs.save("Nablus-Bin-SRS.pptx")
print("slides:", len(prs.slides.__iter__.__self__._sldIdLst))
