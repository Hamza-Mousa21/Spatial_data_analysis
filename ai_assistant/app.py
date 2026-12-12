
import asyncio
import json
import os
import re
import sys
import html
from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
import requests
import streamlit as st

from folium.plugins import Fullscreen, MarkerCluster
from mcp import Client, StdioServerParameters
from pyproj import Transformer
from streamlit_folium import st_folium
from gis_tools import calculate_transfer_trip, get_truck_routes, resolve_stop_node, DEPOT_NODE
from operations_ui import MUNICIPAL_TZ, render_dispatch, render_driver, render_field_checks
from operations import daily_status
from datetime import datetime


# =========================================================
# CONFIGURATION
# =========================================================

PROJECT_DIR = Path(__file__).resolve().parent.parent
SERVER_PATH = PROJECT_DIR / "ai_assistant" / "mcp_server.py"

GPKG_PATH = PROJECT_DIR / "nablus.gpkg"
TRANSFER_GPKG_PATH = PROJECT_DIR / "nablus_transfer_routes.gpkg"

MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:4b")
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"

BASE_LAYERS = [
    "bin_sites",
    "boundary",
    "buildings",
    "buildings_full",
    "buildings_pop",
    "collection_routes",
    "containers",
    "depot",
    "osm_levels",
    "pop_grid",
    "proposed_bins",
    "route_stops",
    "sairafi_station",
]

TRANSFER_LAYERS = [
    "collection_routes",
    "transfer_station",
    "route_stops",
]

LAYER_NAMES = {
    "bin_sites": "مواقع الحاويات المختارة",
    "boundary": "حدود منطقة الدراسة",
    "buildings": "المباني",
    "buildings_full": "جميع المباني",
    "buildings_pop": "المباني والسكان والنفايات",
    "collection_routes": "مسارات شاحنات جمع النفايات",
    "containers": "الحاويات",
    "depot": "موقع البلدية",
    "osm_levels": "ارتفاعات المباني والطوابق",
    "pop_grid": "شبكة توزيع السكان",
    "proposed_bins": "مواقع الحاويات المقترحة",
    "route_stops": "نقاط توقف الشاحنات",
    "sairafi_station": "محطة الصيرفي",
    "collection_routes_transfer": "مسارات النقل الإضافية",
    "transfer_station": "محطة الصيرفي - النقل",
}

LAYER_COLORS = {
    "boundary": "#f59e0b",
    "buildings": "#94a3b8",
    "buildings_full": "#64748b",
    "buildings_pop": "#e879f9",
    "containers": "#06b6d4",
    "bin_sites": "#22c55e",
    "collection_routes": "#f97316",
    "collection_routes_transfer": "#a855f7",
    "depot": "#16a34a",
    "osm_levels": "#8b5cf6",
    "pop_grid": "#eab308",
    "proposed_bins": "#ef4444",
    "route_stops": "#0ea5e9",
    "sairafi_station": "#14b8a6",
    "transfer_station": "#a855f7",
}

POINT_STYLES = {
    "containers": {
        "color": "#06b6d4",
        "radius": 3,
        "cluster": True,
        "symbol": "●",
    },
    "bin_sites": {
        "color": "#22c55e",
        "radius": 6,
        "cluster": False,
        "symbol": "♻",
    },
    "proposed_bins": {
        "color": "#ef4444",
        "radius": 5,
        "cluster": False,
        "symbol": "＋",
    },
    "route_stops": {
        "color": "#0ea5e9",
        "radius": 3,
        "cluster": True,
        "symbol": "●",
    },
    "osm_levels": {
        "color": "#8b5cf6",
        "radius": 3,
        "cluster": True,
        "symbol": "●",
    },
    "depot": {
        "color": "#16a34a",
        "radius": 9,
        "cluster": False,
        "symbol": "🏢",
    },
    "sairafi_station": {
        "color": "#14b8a6",
        "radius": 9,
        "cluster": False,
        "symbol": "♻",
    },
    "transfer_station": {
        "color": "#a855f7",
        "radius": 9,
        "cluster": False,
        "symbol": "🚛",
    },
}

DEFAULT_VISIBILITY = {
    "boundary": True,
    "depot": True,
    "bin_sites": False,
    "collection_routes": False,
    "sairafi_station": False,
    "transfer_station": False,
    "containers": False,
    "proposed_bins": False,
    "buildings": False,
    "buildings_full": False,
    "buildings_pop": False,
    "pop_grid": False,
    "route_stops": False,
    "osm_levels": False,
    "collection_routes_transfer": False,
}

SIMPLIFY_TOLERANCE = {
    "buildings": 1.5,
    "buildings_full": 2.0,
    "buildings_pop": 1.5,
    "pop_grid": 3.0,
    "collection_routes": 0.5,
    "collection_routes_transfer": 0.5,
}

SYSTEM_PROMPT = """
أنت مساعد ذكي متخصص في مشروع إدارة النفايات في مدينة نابلس.

أجب باللغة العربية وبأسلوب واضح ومختصر.

قواعد مهمة:
1. استخدم أدوات GIS للحصول على البيانات الحقيقية.
2. لا تخترع أرقاماً أو نتائج.
3. عندما يسأل المستخدم عن أقصر طريق إلى مبنى برقم معين،
   استخدم find_route_to_building.
4. عندما يسأل عن أقصر طريق بين عقدتين،
   استخدم find_shortest_route.
5. عند السؤال عن أقرب الحاويات، استخدم find_nearest_containers.
6. عند السؤال عن تغطية الحاويات، استخدم analyze_container_coverage.
7. عند السؤال عن المباني، استخدم search_buildings أو get_building_info.
8. عند السؤال عن مسارات شاحنة معينة، استخدم get_truck_routes.
9. وضح المسافة والوحدات عند توفرها.
10. لا تدّع أنك عرضت نتيجة على الخريطة إذا لم ترجع الأداة بيانات مكانية صالحة.
11. إذا كان المكان غير محدد، اطلب رقم المبنى أو معلومة تساعد في تحديد الموقع.
"""


# =========================================================
# PAGE CONFIG
# =========================================================

st.set_page_config(
    page_title="Nablus Waste Intelligence",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# =========================================================
# CUSTOM STYLE
# =========================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Cairo', sans-serif;
}

.stApp {
    background: #0b1220;
    color: #e5e7eb;
}

header[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    padding-top: 1.2rem;
    padding-bottom: 1rem;
    max-width: 1800px;
}

h1, h2, h3 {
    color: #f8fafc !important;
}

[data-testid="stSidebar"] {
    background: #111c30;
    border-right: 1px solid #26354d;
}

[data-testid="stMetric"] {
    background: #142238;
    border: 1px solid #263b58;
    padding: 13px;
    border-radius: 12px;
}

[data-testid="stMetricLabel"] {
    color: #94a3b8;
}

[data-testid="stMetricValue"] {
    color: #f8fafc;
}

.stChatMessage {
    background: #142238;
    border: 1px solid #263b58;
    border-radius: 12px;
}

.stChatInput textarea {
    background: #142238;
    color: white;
}

.stButton button {
    border-radius: 9px;
}

.dashboard-title {
    font-size: 30px;
    font-weight: 800;
    color: #f8fafc;
}

.dashboard-subtitle {
    color: #94a3b8;
    font-size: 13px;
}

.section-label {
    color: #38bdf8;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 1px;
}
</style>
""", unsafe_allow_html=True)


# =========================================================
# OLLAMA AND MCP
# =========================================================

def ask_model(messages, tools):

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": messages,
            "tools": tools,
            "stream": False,
            "think": False,
            "options": {"num_predict": 160},
        },
        timeout=180,
    )

    response.raise_for_status()

    return response.json()["message"]


def extract_tool_result(result):

    text_parts = []

    for item in result.content:
        if hasattr(item, "text"):
            text_parts.append(item.text)

    return "\n".join(text_parts)


def get_map_result(tool_name, result_text):

    try:
        parsed = json.loads(result_text)
    except (json.JSONDecodeError, TypeError):
        return None

    if not isinstance(parsed, dict):
        return None

    if parsed.get("error"):
        return None

    if tool_name in [
        "find_route_to_building",
        "find_shortest_route",
    ]:
        return None

    map_geojson = parsed.get("map_geojson")

    if isinstance(map_geojson, dict) and map_geojson.get("features"):
        return {
            "tool": tool_name,
            "title": tool_name,
            "geojson": map_geojson,
            "kind": "features",
            "details": parsed,
        }

    route_geojson = parsed.get("geojson")

    if isinstance(route_geojson, dict) and route_geojson.get("geometry"):
        return {
            "tool": tool_name,
            "title": tool_name,
            "geojson": route_geojson,
            "kind": "route",
            "details": parsed,
        }

    return None


def compact_tool_result(result_text):
    """Keep route geometry on the map and send only its attributes to Ollama."""
    try:
        payload = json.loads(result_text)
    except (TypeError, ValueError):
        return result_text
    if not isinstance(payload, dict):
        return result_text
    return json.dumps({
        key: value for key, value in payload.items()
        if key not in {"geojson", "map_geojson", "path"}
    }, ensure_ascii=False)


def answer_truck_lookup(question, mode):
    """Answer explicit truck-route lookups immediately from the GIS data."""
    normalized = question.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    truck = re.search(r"(?:الشاحنة|شاحنة)\s*(?:رقم\s*)?(\d{1,4})", normalized)
    if not truck or not re.search(r"مسار|رحل|جول|وقف|تأك|تفقد", normalized):
        return None
    if re.search(r"(?:الموجة|موجة|الرحلة|رحلة)\s*\d", normalized):
        return None
    number = int(truck.group(1))
    if "الصيرفي" in normalized:
        mode = "transfer"
    published = get_truck_routes(number, mode)
    if not published["routes"]:
        return f"ما في رحلات للشاحنة {number} ضمن الخطة المختارة.", None
    labels = [f"للشاحنة {number} **{published['total_trips']} رحلة** ضمن الخطة المختارة."]
    features = []
    for trip in published["routes"]:
        title = f"الموجة {trip['wave']}، الرحلة {trip['trip']}"
        if mode != "transfer":
            labels.append(f"- {title} · {trip['stops']} وقفة · {trip['distance_km']:.2f} كم حسب الخطة المنشورة.")
            continue
        result = calculate_transfer_trip(number, trip["wave"], trip["trip"], False)
        legs = result.get("outbound", [])
        if not legs or any("error" in leg for leg in [*legs, result["return"]]):
            labels.append(f"- {title} · في وصلة متعذّرة بالحساب.")
            continue
        outbound = sum(leg["distance_m"] for leg in legs) / 1000
        back = result["return"]["distance_m"] / 1000
        labels.append(f"- {title} · {trip['stops']} وقفة · {outbound:.2f} كم للصيرفي و{back:.2f} كم رجعة للبلدية.")
        for direction, segments in (("الروحة", legs), ("الرجعة", [result["return"]])):
            features.append({
                "type": "Feature", "properties": {"direction": direction, "trip": title},
                "geometry": {"type": "MultiLineString", "coordinates": [
                    leg["geojson"]["geometry"]["coordinates"] for leg in segments
                    if leg["distance_m"] > 0
                ]},
            })
    data = {"type": "FeatureCollection", "features": features} if mode == "transfer" else published["map_geojson"]
    mapped = {"tool": "get_truck_routes", "kind": "features", "title": f"رحلات الشاحنة {number}",
              "geojson": data, "details": {}} if data["features"] else None
    return "\n".join(labels), mapped


async def run_assistant(chat_history, question, route_mode="transfer"):
    lookup = answer_truck_lookup(question, route_mode)
    if lookup is not None:
        content, mapped = lookup
        history = chat_history + [{"role": "user", "content": question}]
        return content, history, None, mapped

    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
    )

    route_result = None
    map_result = None

    async with Client(server) as client:

        mcp_tools = await client.list_tools()

        tools = []

        for tool in mcp_tools.tools:
            tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.input_schema,
                },
            })

        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT + f"\nCurrent route mode is {route_mode}. Pass this mode explicitly to route tools unless the user requests the other plan.",
            }
        ] + [
            {"role": item["role"], "content": item["content"][:1600]}
            for item in chat_history
            if item["role"] in {"user", "assistant"} and isinstance(item.get("content"), str)
            and item["content"].strip()
        ][-6:]

        messages.append({
            "role": "user",
            "content": question,
        })

        for _ in range(5):

            answer = ask_model(messages, tools)
            answer.pop("thinking", None)
            messages.append(answer)

            tool_calls = answer.get("tool_calls", [])

            if not tool_calls:
                content = (answer.get("content") or "").strip()
                if not content:
                    content = "Ollama رجّع ردًا فارغًا. إذا بدك مسار شاحنة، جرّب «ورّجيني مسار الشاحنة ٧»."
                return (
                    content,
                    chat_history + [{"role": "user", "content": question}],
                    route_result,
                    map_result,
                )

            for call in tool_calls:

                name = call["function"]["name"]
                arguments = call["function"]["arguments"]

                if isinstance(arguments, str):
                    arguments = json.loads(arguments)

                result = await client.call_tool(name, arguments)
                result_text = extract_tool_result(result)

                new_map_result = get_map_result(
                    name,
                    result_text,
                )

                if new_map_result:
                    map_result = new_map_result

                if name in [
                    "find_route_to_building",
                    "find_shortest_route",
                ]:
                    try:
                        parsed = json.loads(result_text)
                        if parsed.get("geojson"):
                            route_result = parsed
                    except (json.JSONDecodeError, AttributeError):
                        pass

                messages.append({
                    "role": "tool",
                    "tool_name": name,
                    "content": compact_tool_result(result_text),
                })

        return (
            "وصلنا للحد الأقصى من استدعاءات الأدوات.",
            chat_history + [{"role": "user", "content": question}],
            route_result,
            map_result,
        )


# =========================================================
# LOAD GIS DATA
# =========================================================

@st.cache_data(show_spinner=False)
def load_all_layers():

    layers = {}

    for layer_name in BASE_LAYERS:

        try:
            frame = gpd.read_file(
                GPKG_PATH,
                layer=layer_name,
            )
            layers[layer_name] = frame

        except Exception as error:
            print(f"Could not load {layer_name}: {error}")

    if TRANSFER_GPKG_PATH.exists():

        for layer_name in TRANSFER_LAYERS:

            try:
                frame = gpd.read_file(
                    TRANSFER_GPKG_PATH,
                    layer=layer_name,
                )

                key = (
                    "collection_routes_transfer"
                    if layer_name == "collection_routes"
                    else "route_stops_transfer" if layer_name == "route_stops"
                    else layer_name
                )

                layers[key] = frame

            except Exception as error:
                print(
                    f"Could not load transfer layer "
                    f"{layer_name}: {error}"
                )

    return layers


@st.cache_data(show_spinner=False)
def get_project_stats():

    containers = gpd.read_file(
        GPKG_PATH,
        layer="containers",
    )

    buildings = gpd.read_file(
        GPKG_PATH,
        layer="buildings_pop",
    )

    return {
        "containers": len(containers),
        "buildings": len(buildings),
        "population": (
            float(buildings["pop"].fillna(0).sum())
            if "pop" in buildings.columns else 0
        ),
        "waste": (
            float(containers["kg_day"].fillna(0).sum())
            if "kg_day" in containers.columns else 0
        ),
    }


# =========================================================
# PREPARE LAYER GEOJSON
# =========================================================

@st.cache_data(show_spinner=False)
def prepare_layer_geojson(
    layer_name,
    source_path,
    file_modified,
    tolerance,
):

    actual_layer_name = layer_name

    if layer_name.endswith("_transfer"):
        actual_layer_name = layer_name.removesuffix("_transfer")

    frame = gpd.read_file(
        source_path,
        layer=actual_layer_name,
    )

    if frame.empty:
        return None, []

    if (
        tolerance > 0
        and frame.crs is not None
        and frame.crs.is_projected
    ):
        frame = frame.copy()
        frame.geometry = frame.geometry.simplify(
            tolerance,
            preserve_topology=True,
        )

    if frame.crs is not None:
        frame = frame.to_crs("EPSG:4326")

    tooltip_fields = [
        column
        for column in frame.columns
        if column not in {"geometry", "fid"}
    ][:6]

    geojson = json.loads(
        frame.to_json(drop_id=True)
    )

    return geojson, tooltip_fields


def get_layer_source(name):

    if name in [
        "collection_routes_transfer",
        "route_stops_transfer",
        "transfer_station",
    ]:
        return TRANSFER_GPKG_PATH

    return GPKG_PATH


def get_layer_tolerance(name):
    return SIMPLIFY_TOLERANCE.get(name, 0)


# =========================================================
# MAP HELPERS
# =========================================================

def safe_properties(properties):

    result = {}

    for key, value in (properties or {}).items():

        if value is None:
            result[key] = "غير متوفر"
        else:
            result[key] = str(value)

    return result


def make_popup(properties, title):

    properties = safe_properties(properties)

    rows = ""

    for key, value in list(properties.items())[:8]:

        rows += (
            "<tr>"
            f"<th style='text-align:right;padding:5px'>{html.escape(str(key))}</th>"
            f"<td style='padding:5px'>{html.escape(str(value))}</td>"
            "</tr>"
        )

    content = f"""
    <div style="font-family:Arial;min-width:180px">
        <h4 style="margin:4px 0;color:#0f172a">
            {html.escape(title)}
        </h4>
        <table style="font-size:12px">
            {rows}
        </table>
    </div>
    """

    return folium.Popup(
        content,
        max_width=350,
    )


def normalize_route_coordinates(coordinates):

    if not coordinates:
        return []

    first_x = coordinates[0][0]
    first_y = coordinates[0][1]

    if abs(first_x) > 180 or abs(first_y) > 90:

        transformer = Transformer.from_crs(
            "EPSG:32636",
            "EPSG:4326",
            always_xy=True,
        )

        result = []

        for x, y in coordinates:
            lon, lat = transformer.transform(x, y)
            result.append([lat, lon])

        return result

    return [
        [coordinate[1], coordinate[0]]
        for coordinate in coordinates
    ]


def add_point_feature(
    feature_group,
    name,
    coordinates,
    properties,
    title,
):

    if not coordinates or len(coordinates) < 2:
        return

    lon = coordinates[0]
    lat = coordinates[1]

    if lon is None or lat is None:
        return

    style = POINT_STYLES.get(
        name,
        {
            "color": LAYER_COLORS.get(name, "#64748b"),
            "radius": 4,
            "cluster": False,
            "symbol": "●",
        },
    )

    color = style["color"]
    radius = style["radius"]

    popup = make_popup(properties, title)

    tooltip_text = title

    if properties:
        first_values = list(properties.values())[:2]
        tooltip_text += " | " + " | ".join(
            str(value) for value in first_values
        )

    important_layers = {
        "depot",
        "sairafi_station",
        "transfer_station",
    }

    if name in important_layers:

        symbol = style["symbol"]

        icon_html = f"""
        <div style="
            width:30px;
            height:30px;
            border-radius:50%;
            background:{color};
            border:3px solid white;
            box-shadow:0 1px 6px #111827;
            display:flex;
            align-items:center;
            justify-content:center;
            color:white;
            font-size:15px;
            font-weight:bold;
        ">{symbol}</div>
        """

        icon = folium.DivIcon(
            html=icon_html,
            icon_size=(30, 30),
            icon_anchor=(15, 15),
        )

        folium.Marker(
            location=[lat, lon],
            icon=icon,
            tooltip=tooltip_text,
            popup=popup,
        ).add_to(feature_group)

    else:

        folium.CircleMarker(
            location=[lat, lon],
            radius=radius,
            color=color,
            weight=1,
            fill=True,
            fill_color=color,
            fill_opacity=0.85,
            tooltip=tooltip_text,
            popup=popup,
        ).add_to(feature_group)


def add_point_layer(
    map_object,
    name,
    geojson,
    tooltip_fields,
):

    title = LAYER_NAMES.get(name, name)
    style = POINT_STYLES.get(name, {})
    use_cluster = style.get("cluster", False)

    feature_group = folium.FeatureGroup(
        name=title,
        show=True,
    )

    target = feature_group

    if use_cluster:

        target = MarkerCluster(
            name=f"{title} - تجميع النقاط",
            options={
                "showCoverageOnHover": False,
                "spiderfyOnMaxZoom": True,
                "disableClusteringAtZoom": 17,
                "maxClusterRadius": 45,
            },
        )

        target.add_to(feature_group)

    for feature in geojson.get("features", []):

        geometry = feature.get("geometry")

        if not geometry:
            continue

        geometry_type = geometry.get("type")
        coordinates = geometry.get("coordinates", [])
        properties = feature.get("properties", {})

        if geometry_type == "Point":

            add_point_feature(
                target,
                name,
                coordinates,
                properties,
                title,
            )

        elif geometry_type == "MultiPoint":

            for point_coordinates in coordinates:

                add_point_feature(
                    target,
                    name,
                    point_coordinates,
                    properties,
                    title,
                )

    feature_group.add_to(map_object)


def route_color(feature):

    properties = feature.get("properties", {})
    truck = properties.get("truck")

    try:

        truck_number = int(truck)

        palette = [
            "#f97316",
            "#06b6d4",
            "#a855f7",
            "#22c55e",
            "#eab308",
            "#ec4899",
            "#3b82f6",
            "#14b8a6",
            "#f43f5e",
            "#84cc16",
        ]

        return palette[truck_number % len(palette)]

    except (ValueError, TypeError):
        return "#f97316"


def add_layer_to_map(
    map_object,
    name,
    geojson,
    tooltip_fields,
):

    if not geojson:
        return

    features = geojson.get("features", [])

    if not features:
        return

    title = LAYER_NAMES.get(name, name)
    color = LAYER_COLORS.get(name, "#64748b")

    geometry_types = {
        feature.get("geometry", {}).get("type")
        for feature in features
        if feature.get("geometry")
    }

    point_types = {
        "Point",
        "MultiPoint",
    }

    if geometry_types and geometry_types.issubset(point_types):

        add_point_layer(
            map_object,
            name,
            geojson,
            tooltip_fields,
        )
        return

    def style_function(feature):

        if name in [
            "collection_routes",
            "collection_routes_transfer",
        ]:
            return {
                "color": route_color(feature),
                "weight": 3,
                "opacity": 0.85,
            }

        if name == "boundary":
            return {
                "color": color,
                "weight": 3,
                "fill": False,
                "fillOpacity": 0,
            }

        if name == "buildings_pop":

            pop = (
                feature.get("properties", {}).get("pop", 0)
                or 0
            )

            try:
                pop = float(pop)
            except (ValueError, TypeError):
                pop = 0

            if pop < 20:
                fill = "#fef3c7"
            elif pop < 50:
                fill = "#f59e0b"
            elif pop < 100:
                fill = "#ea580c"
            else:
                fill = "#991b1b"

            return {
                "color": "#475569",
                "weight": 0.5,
                "fillColor": fill,
                "fillOpacity": 0.55,
            }

        if name in ["buildings", "buildings_full"]:

            return {
                "color": color,
                "weight": 0.6,
                "fillColor": color,
                "fillOpacity": 0.22,
            }

        if name == "pop_grid":

            return {
                "color": "#ca8a04",
                "weight": 0.6,
                "fillColor": "#eab308",
                "fillOpacity": 0.25,
            }

        return {
            "color": color,
            "weight": 1,
            "fillColor": color,
            "fillOpacity": 0.3,
        }

    def highlight_function(feature):

        return {
            "weight": 3,
            "fillOpacity": 0.65,
        }

    feature_group = folium.FeatureGroup(
        name=title,
        show=True,
    )

    tooltip = None
    popup = None

    if tooltip_fields:

        valid_fields = [
            field
            for field in tooltip_fields
            if field in features[0].get("properties", {})
        ]

        if valid_fields:

            tooltip = folium.GeoJsonTooltip(
                fields=valid_fields[:4],
                aliases=valid_fields[:4],
                sticky=True,
            )

            popup = folium.GeoJsonPopup(
                fields=valid_fields,
                aliases=valid_fields,
                labels=True,
                localize=True,
                max_width=350,
            )

    folium.GeoJson(
        geojson,
        name=title,
        style_function=style_function,
        highlight_function=highlight_function,
        tooltip=tooltip,
        popup=popup,
    ).add_to(feature_group)

    feature_group.add_to(map_object)


# =========================================================
# AI RESULT DISPLAY
# =========================================================

def add_ai_result_to_map(map_object, result):

    if not result:
        return

    geojson = result.get("geojson")

    if not isinstance(geojson, dict):
        return

    kind = result.get("kind")
    title = result.get("title", "AI GIS Result")

    feature_group = folium.FeatureGroup(
        name=f"نتيجة المساعد: {title}",
        show=True,
    )

    if kind == "route":

        geometry = geojson.get("geometry", {})
        coordinates = geometry.get("coordinates", [])

        if not coordinates:
            return

        route_points = normalize_route_coordinates(
            coordinates
        )

        if not route_points:
            return

        folium.PolyLine(
            route_points,
            color="#2563eb",
            weight=7,
            opacity=0.95,
            tooltip="مسار AI GIS",
        ).add_to(feature_group)

        folium.CircleMarker(
            route_points[0],
            radius=7,
            color="#16a34a",
            fill=True,
            fill_color="#16a34a",
            tooltip="بداية المسار",
        ).add_to(feature_group)

        folium.CircleMarker(
            route_points[-1],
            radius=7,
            color="#dc2626",
            fill=True,
            fill_color="#dc2626",
            tooltip="نهاية المسار",
        ).add_to(feature_group)

        feature_group.add_to(map_object)
        map_object.fit_bounds(route_points)
        return

    if kind == "features":

        features = geojson.get("features", [])

        if not features:
            return

        geometry_types = {
            feature.get("geometry", {}).get("type")
            for feature in features
            if feature.get("geometry")
        }

        if geometry_types.issubset({"Point", "MultiPoint"}):

            for feature in features:

                geometry = feature.get("geometry", {})
                properties = feature.get("properties", {})
                coords = geometry.get("coordinates", [])

                if geometry.get("type") == "Point":

                    add_point_feature(
                        feature_group,
                        "ai_result",
                        coords,
                        properties,
                        title,
                    )

                elif geometry.get("type") == "MultiPoint":

                    for point in coords:
                        add_point_feature(
                            feature_group,
                            "ai_result",
                            point,
                            properties,
                            title,
                        )

        else:

            valid_fields = list(
                features[0].get("properties", {}).keys()
            )[:5]

            folium.GeoJson(
                geojson,
                name=title,
                style_function=lambda feature: {
                    "color": "#facc15",
                    "weight": 3,
                    "fillColor": "#facc15",
                    "fillOpacity": 0.4,
                },
                tooltip=folium.GeoJsonTooltip(
                    fields=valid_fields,
                    sticky=True,
                ) if valid_fields else None,
            ).add_to(feature_group)

        feature_group.add_to(map_object)

        try:

            bounds = folium.GeoJson(geojson).get_bounds()

            if bounds and len(bounds) == 2:
                map_object.fit_bounds(bounds)

        except Exception:
            pass


# =========================================================
# AI ROUTE DISPLAY
# =========================================================

def add_route_to_map(map_object, route, layers):

    if not route:
        return

    geojson = route.get("geojson")

    if not geojson:
        return

    geometry = geojson.get("geometry", {})
    coordinates = geometry.get("coordinates", [])

    if not coordinates:
        return

    route_points = normalize_route_coordinates(
        coordinates
    )

    if not route_points:
        return

    route_group = folium.FeatureGroup(
        name="مسار التوجيه المحسوب",
        show=True,
    )

    folium.PolyLine(
        route_points,
        color="#2563eb",
        weight=7,
        opacity=0.95,
        tooltip="مسار أقصر طريق",
    ).add_to(route_group)

    folium.CircleMarker(
        route_points[0],
        radius=7,
        color="#16a34a",
        fill=True,
        fill_color="#16a34a",
        tooltip="بداية المسار",
    ).add_to(route_group)

    folium.CircleMarker(
        route_points[-1],
        radius=7,
        color="#dc2626",
        fill=True,
        fill_color="#dc2626",
        tooltip="نهاية المسار",
    ).add_to(route_group)

    building_id = route.get("building_id")

    if building_id is not None and "buildings_pop" in layers:

        buildings = layers["buildings_pop"]

        if "bldg_id" in buildings.columns:

            building = buildings[
                buildings["bldg_id"].astype(str)
                == str(building_id)
            ]

            if not building.empty:

                point = building.geometry.iloc[0].centroid

                if building.crs is not None:

                    point_frame = gpd.GeoDataFrame(
                        geometry=[point],
                        crs=building.crs,
                    ).to_crs("EPSG:4326")

                    point = point_frame.geometry.iloc[0]

                folium.Marker(
                    [point.y, point.x],
                    tooltip=f"المبنى رقم {building_id}",
                    popup=f"المبنى رقم {building_id}",
                    icon=folium.DivIcon(
                        html="""
                        <div style="
                            background:#dc2626;
                            color:white;
                            border:2px solid white;
                            border-radius:50%;
                            width:28px;
                            height:28px;
                            text-align:center;
                            line-height:24px;
                            font-size:16px;
                        ">⌂</div>
                        """,
                        icon_size=(28, 28),
                        icon_anchor=(14, 14),
                    ),
                ).add_to(route_group)

    route_group.add_to(map_object)
    map_object.fit_bounds(route_group.get_bounds())


# =========================================================
# TRUCK ROUTE HELPERS
# =========================================================

def sort_values(values):

    return sorted(
        values,
        key=lambda value: (
            0,
            int(str(value))
        ) if str(value).isdigit() else (
            1,
            str(value)
        ),
    )


def get_location_layer(layers, location_name, route_mode):

    normalized = str(location_name).strip().lower()

    if any(
        word in normalized
        for word in ["sairafi", "الصيرفي"]
    ):

        if route_mode == "transfer":
            station = layers.get("transfer_station")

            if station is not None and not station.empty:
                return station

        station = layers.get("sairafi_station")

        if station is not None and not station.empty:
            return station

        return layers.get("transfer_station")

    if any(
        word in normalized
        for word in [
            "municipality",
            "nablus",
            "البلدية",
            "بلدية",
        ]
    ):
        return layers.get("depot")

    return None


def add_location_marker(
    map_object,
    layers,
    location_name,
    marker_label,
    route_mode,
):

    if not location_name:
        return

    frame = get_location_layer(
        layers,
        location_name,
        route_mode,
    )

    if frame is None or frame.empty:
        return

    point = frame.geometry.iloc[0]

    if point is None or point.is_empty:
        return

    if frame.crs is not None:
        point_frame = gpd.GeoDataFrame(
            geometry=[point],
            crs=frame.crs,
        ).to_crs("EPSG:4326")

        point = point_frame.geometry.iloc[0]

    if "sairafi" in str(location_name).lower() or "الصيرفي" in str(location_name):
        color = "#a855f7"
        symbol = "♻"
    else:
        color = "#16a34a"
        symbol = "🏢"

    icon = folium.DivIcon(
        html=f"""
        <div style="
            width:34px;
            height:34px;
            border-radius:50%;
            background:{color};
            border:3px solid white;
            box-shadow:0 1px 7px #111827;
            display:flex;
            align-items:center;
            justify-content:center;
            color:white;
            font-size:16px;
        ">{symbol}</div>
        """,
        icon_size=(34, 34),
        icon_anchor=(17, 17),
    )

    folium.Marker(
        location=[point.y, point.x],
        icon=icon,
        tooltip=f"{marker_label}: {location_name}",
        popup=f"{marker_label}: {location_name}",
    ).add_to(map_object)


def add_truck_route_to_map(
    map_object,
    selected_route,
    layers,
    route_mode,
    continue_after_unload=False,
):

    if selected_route is None or selected_route.empty:
        return

    route = selected_route.iloc[0]
    geometry = route.geometry

    if geometry is None or geometry.is_empty:
        return

    route_frame = selected_route.copy()

    if route_frame.crs is not None:
        route_frame = route_frame.to_crs("EPSG:4326")

    geometry = route_frame.geometry.iloc[0]

    if geometry.geom_type == "LineString":
        coordinates = list(geometry.coords)
        route_points = [
            [lat, lon]
            for lon, lat in coordinates
        ]

    elif geometry.geom_type == "MultiLineString":
        route_points = [
            [[lat, lon] for lon, lat in line.coords]
            for line in geometry.geoms
        ]

    else:
        return

    if not route_points:
        return

    truck = route.get("truck", "")
    wave = route.get("wave", "")
    trip = route.get("trip", "")

    if route_mode == "transfer":
        line_color = "#a855f7"
        layer_title = "رحلة نقل النفايات المحددة"
    else:
        line_color = "#f97316"
        layer_title = "رحلة جمع النفايات المحددة"

    properties = {
        "الشاحنة": truck,
        "الموجة": wave,
        "الرحلة": trip,
        "نقاط التوقف": route.get("stops", ""),
        "المسافة (كم)": route.get("km", ""),
        "المدة (دقيقة)": route.get("minutes", ""),
    }

    if route_mode == "transfer":

        properties["نقطة البداية"] = route.get("start", "")
        properties["محطة التفريغ"] = route.get("unload", "")
        properties["وقت التفريغ (دقيقة)"] = route.get("unload_min", "")
        properties["نقطة النهاية"] = route.get("end", "")

    popup = make_popup(
        properties,
        f"الشاحنة {truck} - الموجة {wave} - الرحلة {trip}",
    )

    route_group = folium.FeatureGroup(
        name=layer_title,
        show=True,
    )

    if route_mode == "transfer":
        trip_paths = calculate_transfer_trip(int(truck), int(wave), int(trip))
        route_group.layer_name = "الروحة: البلدية ← الوقفات ← الصيرفي"
        after_unload = trip_paths.get("next") if continue_after_unload else trip_paths.get("return")
        return_group = folium.FeatureGroup(
            name="من الصيرفي إلى الجولة التالية" if continue_after_unload else "الرجعة: الصيرفي إلى البلدية",
            show=True,
        )
        for group, color, dash, segments in (
            (route_group, "#087f76", None, trip_paths.get("outbound", [])),
            (return_group, "#6941b1", "8 8", [after_unload or {}]),
        ):
            for segment in segments:
                feature = segment.get("geojson")
                if not feature or segment["distance_m"] == 0:
                    continue
                coordinates = feature["geometry"]["coordinates"]
                folium.PolyLine(
                    [[lat, lon] for lon, lat in coordinates], color=color,
                    weight=6 if dash else 8, dash_array=dash,
                    tooltip=f"{segment['from']} → {segment['to']} · {segment['distance_m']:,.0f} م",
                ).add_to(group)
        return_group.add_to(map_object)
    else:
        folium.PolyLine(route_points, color=line_color, weight=7, popup=popup).add_to(route_group)

    stop_layer = layers.get("route_stops_transfer" if route_mode == "transfer" else "route_stops")
    if route_mode == "transfer":
        for position, stop in enumerate(trip_paths.get("stops", []), 1):
            if stop["point"] is None:
                continue
            offset_label = f' · وصول مقترح يبعد {stop["offset"]} م' if stop["offset"] else ""
            color = "#a65116" if stop["offset"] else "#173e51"
            folium.Marker(
                stop["point"],
                tooltip=f'وقفة {position} · ترتيبها السابق {stop["seq"]}{offset_label}',
                icon=folium.DivIcon(html=f'<div style="background:{color};color:white;border-radius:50%;width:23px;text-align:center">{position}</div>'),
            ).add_to(route_group)
    elif stop_layer is not None:
        current = stop_layer[
            (stop_layer["truck"] == truck)
            & (stop_layer["wave"] == wave)
            & (stop_layer["trip"] == trip)
        ].sort_values("seq").to_crs("EPSG:4326")
        for stop in current.itertuples():
            folium.Marker(
                [stop.geometry.y, stop.geometry.x],
                tooltip=f"وقفة {stop.seq} · {stop.bins} حاوية",
                icon=folium.DivIcon(html=f'<div style="background:#173e51;color:white;border-radius:50%;width:23px;text-align:center">{int(stop.seq)}</div>'),
            ).add_to(route_group)

    route_group.add_to(map_object)

    if route_mode == "transfer":

        add_location_marker(map_object, layers, "Nablus Municipality", "الانطلاق والرجوع", route_mode)
        add_location_marker(map_object, layers, "Al-Sairafi", "محطة التفريغ", route_mode)

    else:

        add_location_marker(
            map_object,
            layers,
            "Nablus Municipality",
            "بداية ونهاية الرحلة",
            route_mode,
        )

    groups = [route_group, return_group] if route_mode == "transfer" else [route_group]
    corners = [
        point for group in groups for point in group.get_bounds()
        if all(value is not None for value in point)
    ]
    if corners:
        map_object.fit_bounds(corners)


# =========================================================
# SELECTED BUILDING
# =========================================================

def add_selected_building(map_object, layers, building_id):

    if building_id is None:
        return

    buildings = layers.get("buildings_pop")

    if buildings is None or buildings.empty:
        return

    if "bldg_id" not in buildings.columns:
        return

    selected = buildings[
        buildings["bldg_id"].astype(str) == str(building_id)
    ]

    if selected.empty:
        return

    selected = selected.to_crs("EPSG:4326")
    geometry = selected.geometry.iloc[0]

    folium.GeoJson(
        json.loads(selected.to_json(drop_id=True)),
        name=f"المبنى المحدد {building_id}",
        style_function=lambda feature: {
            "color": "#facc15",
            "weight": 4,
            "fillColor": "#facc15",
            "fillOpacity": 0.65,
        },
        tooltip=f"المبنى رقم {building_id}",
    ).add_to(map_object)

    center = geometry.centroid

    map_object.location = [center.y, center.x]
    map_object.zoom_start = 17


# =========================================================
# MAP LEGEND
# =========================================================

def add_map_legend(map_object):

    legend_html = """
    <div style="
        position: fixed;
        bottom: 25px;
        left: 25px;
        z-index: 9999;
        background: rgba(15,23,42,0.94);
        color: white;
        padding: 12px 15px;
        border-radius: 10px;
        border: 1px solid #475569;
        font-family: Arial;
        font-size: 12px;
        min-width: 155px;
        box-shadow: 0 2px 10px rgba(0,0,0,0.3);
    ">
        <div style="font-weight:bold;margin-bottom:8px">
            دليل الخريطة
        </div>

        <div style="margin:5px 0">
            <span style="color:#06b6d4">●</span>
            الحاويات
        </div>

        <div style="margin:5px 0">
            <span style="color:#22c55e">●</span>
            مواقع الحاويات المختارة
        </div>

        <div style="margin:5px 0">
            <span style="color:#ef4444">●</span>
            المواقع المقترحة
        </div>

        <div style="margin:5px 0">
            <span style="color:#f97316">━</span>
            مسارات الجمع
        </div>

        <div style="margin:5px 0">
            <span style="color:#a855f7">━</span>
            مسارات النقل
        </div>

        <div style="margin:5px 0">
            <span style="color:#f59e0b">━</span>
            حدود منطقة الدراسة
        </div>

        <div style="margin:5px 0">
            <span style="color:#16a34a">🏢</span>
            موقع البلدية
        </div>

        <div style="margin:5px 0">
            <span style="color:#a855f7">♻</span>
            محطة الصيرفي
        </div>
    </div>
    """

    map_object.get_root().html.add_child(
        folium.Element(legend_html)
    )


# =========================================================
# BUILD MAIN MAP
# =========================================================

def build_map(
    layers,
    selected_layers,
    route=None,
    map_result=None,
    selected_building=None,
    truck_route=None,
    truck_route_mode="collection",
    continue_after_unload=False,
):

    boundary = layers.get("boundary")

    if boundary is not None and not boundary.empty:

        boundary_frame = boundary

        if boundary_frame.crs is not None:
            boundary_frame = boundary_frame.to_crs(
                "EPSG:4326"
            )

        center = boundary_frame.geometry.iloc[0].centroid
        map_center = [center.y, center.x]

    else:
        map_center = [32.2211, 35.2544]

    map_object = folium.Map(
        location=map_center,
        zoom_start=13,
        tiles=None,
        control_scale=True,
        prefer_canvas=True,
    )

    folium.TileLayer(
        tiles="OpenStreetMap",
        name="OpenStreetMap",
        control=True,
        show=True,
    ).add_to(map_object)

    folium.TileLayer(
        tiles="CartoDB positron",
        name="Light Map",
        control=True,
        show=False,
    ).add_to(map_object)

    folium.TileLayer(
        tiles="CartoDB dark_matter",
        name="Dark Map",
        control=True,
        show=False,
    ).add_to(map_object)

    route_layer_to_hide = (
        "collection_routes_transfer"
        if truck_route_mode == "transfer"
        else "collection_routes"
    )

    for name in selected_layers:
        if name == "route_stops" and truck_route_mode == "transfer":
            name = "route_stops_transfer"
        if truck_route is not None and name in {"route_stops", "route_stops_transfer"}:
            continue

        # لا نعرض جميع الرحلات إذا كان المستخدم اختار رحلة محددة.
        if truck_route is not None and name == route_layer_to_hide:
            continue

        frame = layers.get(name)

        if frame is None or frame.empty:
            continue

        source_path = get_layer_source(name)

        geojson, tooltip_fields = prepare_layer_geojson(
            name,
            str(source_path),
            source_path.stat().st_mtime,
            get_layer_tolerance(name),
        )

        add_layer_to_map(
            map_object,
            name,
            geojson,
            tooltip_fields,
        )

    if route:
        add_route_to_map(
            map_object,
            route,
            layers,
        )

    if map_result:
        add_ai_result_to_map(
            map_object,
            map_result,
        )

    if truck_route is not None:
        add_truck_route_to_map(
            map_object,
            truck_route,
            layers,
            truck_route_mode,
            continue_after_unload,
        )

    if selected_building is not None:
        add_selected_building(
            map_object,
            layers,
            selected_building,
        )

    add_map_legend(map_object)

    folium.LayerControl(
        position="topright",
        collapsed=False,
    ).add_to(map_object)

    Fullscreen(
        position="topleft",
    ).add_to(map_object)

    return map_object


# =========================================================
# SESSION STATE
# =========================================================

LAYER_DEFAULTS_VERSION = 3

if (
    st.session_state.get("layer_defaults_version")
    != LAYER_DEFAULTS_VERSION
):

    st.session_state.selected_layers = [
        "boundary",
        "depot",
    ]

    st.session_state.layer_defaults_version = (
        LAYER_DEFAULTS_VERSION
    )


if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

if "route_result" not in st.session_state:
    st.session_state.route_result = None

if "map_result" not in st.session_state:
    st.session_state.map_result = None

if "selected_building" not in st.session_state:
    st.session_state.selected_building = None

if "selected_layers" not in st.session_state:

    st.session_state.selected_layers = [
        name
        for name, visible in DEFAULT_VISIBILITY.items()
        if visible
    ]


# =========================================================
# LOAD PROJECT
# =========================================================

try:

    with st.spinner("جاري تحميل بيانات المشروع..."):

        layers = load_all_layers()
        stats = get_project_stats()

except Exception as error:

    st.error(f"تعذر تحميل بيانات المشروع: {error}")
    st.stop()


# =========================================================
# HEADER
# =========================================================

st.markdown(
    """
    <div class="dashboard-title">
        🗺️ Nablus Waste Intelligence
    </div>
    <div class="dashboard-subtitle">
        نظام المعلومات الجغرافية الذكي لإدارة النفايات في نابلس
        · GIS Analytics · AI Assistant · Route Optimization
    </div>
    """,
    unsafe_allow_html=True,
)

st.write("")


# =========================================================
# METRICS
# =========================================================

m1, m2, m3, m4, m5 = st.columns(5)

m1.metric(
    "المباني",
    f"{stats['buildings']:,}",
)

m2.metric(
    "الحاويات",
    f"{stats['containers']:,}",
)

default_routes = layers.get("collection_routes_transfer")
if default_routes is None:
    default_routes = layers.get("collection_routes")

m3.metric(
    "رحلات الخطة الافتراضية",
    f"{len(default_routes):,}" if default_routes is not None else "—",
)

m4.metric(
    "السكان التقديريون",
    f"{stats['population']:,.0f}",
)

m5.metric(
    "النفايات اليومية",
    f"{stats['waste']:,.0f} kg",
)

st.write("")


# =========================================================
# SIDEBAR
# =========================================================

with st.sidebar:

    st.markdown("## ⚙️ لوحة التحكم")
    st.divider()

    st.subheader("🗺️ الطبقات")

    st.caption(
        "حدود نابلس وموقع البلدية ظاهران افتراضياً. "
        "فعّل أي طبقة أخرى عند الحاجة."
    )

    selected_layers = []

    for name in layers:

        title = LAYER_NAMES.get(name, name)

        default_value = (
            name in st.session_state.selected_layers
        )

        checked = st.checkbox(
            title,
            value=default_value,
            key=f"layer_toggle_v3_{name}",
        )

        if checked:
            selected_layers.append(name)

    st.session_state.selected_layers = selected_layers

    st.caption(
        f"الطبقات المعروضة: {len(selected_layers)} / {len(layers)}"
    )

    st.divider()

    st.subheader("🏢 البحث عن مبنى")

    building_id = st.number_input(
        "رقم المبنى (Building ID)",
        min_value=1,
        value=2219,
        step=1,
    )

    if st.button(
        "تحديد المبنى",
        use_container_width=True,
    ):

        buildings = layers.get("buildings_pop")

        if buildings is not None and "bldg_id" in buildings.columns:

            selected = buildings[
                buildings["bldg_id"].astype(str)
                == str(building_id)
            ]

            if not selected.empty:

                st.session_state.selected_building = int(
                    building_id
                )

                st.success(
                    f"تم تحديد المبنى {building_id}"
                )

            else:
                st.warning("المبنى غير موجود.")

    if st.session_state.selected_building is not None:

        if st.button(
            "إلغاء تحديد المبنى",
            use_container_width=True,
        ):

            st.session_state.selected_building = None
            st.rerun()

    st.divider()

    st.subheader("إدارة النتائج")

    if st.button(
        "🧹 مسح المحادثة والنتائج",
        use_container_width=True,
    ):

        st.session_state.chat_history = []
        st.session_state.route_result = None
        st.session_state.map_result = None
        st.session_state.selected_building = None

        st.rerun()


# =========================================================
# TRUCK MANAGEMENT
# =========================================================

st.divider()

st.markdown(
    '<div class="section-label">TRUCK MANAGEMENT</div>',
    unsafe_allow_html=True,
)

st.subheader("🚛 إدارة الشاحنات والرحلات")

truck_route_frame = None
driver_route = None
selected_operation = None
service_date = st.date_input("تاريخ وردية الجمع", value=datetime.now(MUNICIPAL_TZ).date()).isoformat()
transfer_routes = layers.get("collection_routes_transfer")
if transfer_routes is not None and not transfer_routes.empty:
    render_dispatch(service_date, transfer_routes)
    access_candidates = []
    transfer_stops = layers.get("route_stops_transfer")
    if transfer_stops is not None:
        for original in transfer_stops["node"].dropna().astype(str).unique():
            target, offset = resolve_stop_node(original, DEPOT_NODE)
            if offset:
                access_candidates.append({"original_node": original, "node": target, "offset": offset})
    station_geometry = layers.get("transfer_station")
    station_label = "مدخل الصيرفي"
    if station_geometry is not None and not station_geometry.empty:
        point = station_geometry.to_crs(4326).geometry.iloc[0]
        station_label += f" · {point.y:.5f}, {point.x:.5f}"
    render_field_checks(station_label, access_candidates)
continue_after_unload = False
truck_route_mode = "collection"

# اختيار نوع المسارات
route_mode_label = st.radio(
    "نوع المسارات",
    options=[
        "جمع النفايات",
        "نقل النفايات إلى محطة الصيرفي",
    ],
    index=1 if "collection_routes_transfer" in layers else 0,
    horizontal=True,
    key="truck_route_mode",
)

if route_mode_label == "جمع النفايات":

    truck_route_mode = "collection"
    routes_frame = layers.get("collection_routes")

    st.caption(
        "مسارات الجمع: الشاحنة تبدأ من البلدية، "
        "تجمع النفايات من الأحياء، ثم تعود إلى البلدية."
    )

else:

    truck_route_mode = "transfer"
    routes_frame = layers.get("collection_routes_transfer")

    st.caption(
        "مسارات النقل: تعرض الرحلات التي تتضمن محطة الصيرفي "
        "ونقاط البداية والنهاية حسب بيانات النقل."
    )

if routes_frame is not None and not routes_frame.empty:

    required_columns = {
        "truck",
        "wave",
        "trip",
    }

    if not required_columns.issubset(set(routes_frame.columns)):

        st.error(
            "بيانات المسارات لا تحتوي على أعمدة الشاحنة والموجة والرحلة."
        )

    else:

        # ---------------------------------------------
        # Truck selection
        # ---------------------------------------------

        truck_options = sort_values(
            routes_frame["truck"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        selected_truck = st.selectbox(
            "1. اختر رقم الشاحنة",
            options=truck_options,
            key=f"truck_selection_{truck_route_mode}",
        )

        truck_all_routes = routes_frame[
            routes_frame["truck"].astype(str) == str(selected_truck)
        ].copy()

        # ---------------------------------------------
        # Truck totals
        # ---------------------------------------------

        total_trips = len(truck_all_routes)

        total_waves = (
            truck_all_routes["wave"].nunique()
            if "wave" in truck_all_routes.columns else 0
        )

        total_stops = (
            pd.to_numeric(
                truck_all_routes["stops"],
                errors="coerce",
            ).fillna(0).sum()
            if "stops" in truck_all_routes.columns else 0
        )

        total_distance = (
            pd.to_numeric(
                truck_all_routes["km"],
                errors="coerce",
            ).fillna(0).sum()
            if "km" in truck_all_routes.columns else 0
        )

        total_minutes = (
            pd.to_numeric(
                truck_all_routes["minutes"],
                errors="coerce",
            ).fillna(0).sum()
            if "minutes" in truck_all_routes.columns else 0
        )

        st.markdown("**إحصائيات الشاحنة كاملة**")

        c1, c2, c3, c4, c5 = st.columns(5)

        c1.metric("عدد الرحلات", f"{total_trips:,}")
        c2.metric("عدد الموجات", f"{total_waves:,}")
        c3.metric("نقاط التوقف", f"{total_stops:,.0f}")
        c4.metric("المسافة الكلية", f"{total_distance:,.2f} km")
        c5.metric("الوقت الكلي", f"{total_minutes:,.1f} min")

        # ---------------------------------------------
        # Wave selection
        # ---------------------------------------------

        wave_options = sort_values(
            truck_all_routes["wave"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        if wave_options:

            selected_wave = st.selectbox(
                "2. اختر الموجة (Wave)",
                options=wave_options,
                key=f"wave_selection_{truck_route_mode}_{selected_truck}",
            )

            wave_routes = truck_all_routes[
                truck_all_routes["wave"].astype(str)
                == str(selected_wave)
            ].copy()

            # -----------------------------------------
            # Trip selection
            # -----------------------------------------

            trip_options = sort_values(
                wave_routes["trip"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )

            if trip_options:

                selected_trip = st.selectbox(
                    "3. اختر الرحلة (Trip)",
                    options=trip_options,
                    key=(
                        f"trip_selection_{truck_route_mode}_"
                        f"{selected_truck}_{selected_wave}"
                    ),
                )

                truck_route_frame = wave_routes[
                    wave_routes["trip"].astype(str)
                    == str(selected_trip)
                ].copy()

                # -------------------------------------
                # Selected trip details
                # -------------------------------------

                if not truck_route_frame.empty:

                    selected_row = truck_route_frame.iloc[0]

                    st.markdown("---")
                    st.markdown("**تفاصيل الرحلة المحددة**")

                    d1, d2, d3, d4 = st.columns(4)

                    d1.metric(
                        "رقم الرحلة",
                        str(selected_row.get("trip", "-")),
                    )

                    d2.metric(
                        "نقاط التوقف",
                        f"{float(selected_row.get('stops', 0) or 0):,.0f}",
                    )

                    d3.metric(
                        "المسافة",
                        f"{float(selected_row.get('km', 0) or 0):,.2f} km",
                    )

                    d4.metric(
                        "المدة",
                        f"{float(selected_row.get('minutes', 0) or 0):,.1f} min",
                    )

                    # ---------------------------------
                    # Transfer itinerary details
                    # ---------------------------------

                    if truck_route_mode == "transfer":
                        calculated = calculate_transfer_trip(
                            int(selected_truck), int(selected_wave), int(selected_trip)
                        )
                        st.caption("حساب مستقل من البلدية، مع تحسين ترتيب الوقفات حسب اتجاه السير. المسافة والمدة أعلاه من الخطة المنشورة قبل إعادة الحساب.")
                        if "error" in calculated:
                            st.error(calculated["error"])
                        else:
                            operation_key = (int(selected_truck), int(selected_wave), int(selected_trip))
                            selected_operation = (operation_key, calculated)
                            driver_route = render_driver(operation_key, calculated, service_date)
                            outbound = calculated["outbound"]
                            if calculated["next"]:
                                continue_after_unload = st.checkbox(
                                    "تابع من الصيرفي إلى أول وقفة بالجولة التالية",
                                    key=f"continue_{selected_truck}_{selected_wave}_{selected_trip}",
                                )
                            return_leg = calculated["next"] if continue_after_unload else calculated["return"]
                            out_col, dump_col, back_col = st.columns(3)
                            def formatted_distance(legs):
                                if any("error" in leg for leg in legs):
                                    return "مسار غير متصل"
                                return f"{sum(leg['distance_m'] for leg in legs)/1000:,.2f} كم"
                            out_col.metric("الروحة عبر الوقفات", formatted_distance(outbound))
                            dump_col.metric("آخر وقفة إلى الصيرفي", formatted_distance(outbound[-1:]))
                            back_col.metric(
                                "إلى الجولة التالية" if continue_after_unload else "الرجعة إلى البلدية",
                                formatted_distance([return_leg]),
                            )
                            if calculated["baseline_m"] is not None:
                                before = calculated["baseline_m"] / 1000
                                after = calculated["optimized_m"] / 1000
                                st.caption(f"نفس الوقفات حتى الصيرفي · قبل {before:.2f} كم · بعد {after:.2f} كم · التوفير {before-after:.2f} كم")
                            snapped = [stop for stop in calculated["stops"] if stop["offset"]]
                            if snapped:
                                details = "، ".join(
                                    f'الوقفة الأصلية {s["seq"]}: {s["offset"]} م' for s in snapped
                                )
                                st.warning("نقاط وصول مقترحة بحاجة لتأكيد ميداني. " + details)
                            if any("error" in segment for segment in [*outbound, return_leg]):
                                st.warning("في وصلات تعذّر حسابها على الشبكة. التفاصيل بالجدول.")
                            with st.expander("تدقيق أقصر طريق بين الوقفات"):
                                st.dataframe([
                                    {"من": leg["from"], "إلى": leg["to"],
                                     "المسافة بالمتر": leg.get("distance_m"),
                                     "الحالة": "متصل" if "error" not in leg else "تعذّر الاتصال"}
                                    for leg in [*outbound, return_leg]
                                ], hide_index=True)

                    else:

                        st.info(
                            "مسار الجمع: من البلدية إلى منطقة الجمع "
                            "ثم العودة إلى البلدية."
                        )

                    # ---------------------------------
                    # Selected truck route table
                    # ---------------------------------

                    display_columns = [
                        column
                        for column in [
                            "wave",
                            "trip",
                            "stops",
                            "km",
                            "minutes",
                            "start",
                            "unload",
                            "unload_min",
                            "end",
                        ]
                        if column in truck_all_routes.columns
                    ]

                    display_table = truck_all_routes[
                        display_columns
                    ].copy()

                    display_table = display_table.rename(
                        columns={
                            "wave": "الموجة",
                            "trip": "رقم الرحلة",
                            "stops": "نقاط التوقف",
                            "km": "المسافة (كم)",
                            "minutes": "المدة (دقيقة)",
                            "start": "نقطة البداية",
                            "unload": "محطة التفريغ",
                            "unload_min": "وقت التفريغ",
                            "end": "نقطة النهاية",
                        }
                    )

                    st.markdown("**جميع رحلات الشاحنة المختارة**")

                    st.dataframe(
                        display_table,
                        use_container_width=True,
                        hide_index=True,
                    )

                    st.success(
                        f"تم اختيار الشاحنة {selected_truck} "
                        f"والموجة {selected_wave} "
                        f"والرحلة {selected_trip}. "
                        "سيظهر المسار المحدد فقط على الخريطة."
                    )

            else:
                st.warning("لا توجد رحلات في هذه الموجة.")

        else:
            st.warning("لا توجد موجات لهذه الشاحنة.")

else:

    if truck_route_mode == "transfer":
        st.warning(
            "لم يتم العثور على مسارات النقل. "
            "تأكد من وجود nablus_transfer_routes.gpkg."
        )
    else:
        st.warning(
            "لم يتم العثور على مسارات الجمع في nablus.gpkg."
        )


# =========================================================
# MAIN DASHBOARD LAYOUT
# =========================================================

map_column, chat_column = st.columns(
    [2.25, 1],
    gap="medium",
)


# =========================================================
# MAP PANEL
# =========================================================

with map_column:

    st.markdown(
        '<div class="section-label">INTERACTIVE GIS MAP</div>',
        unsafe_allow_html=True,
    )

    st.subheader("خريطة نابلس وإدارة النفايات")

    shortcut = st.session_state.get("operation_shortcut")
    shortcut_route = shortcut[1] if shortcut and selected_operation and shortcut[0] == selected_operation[0] else None
    route = driver_route or shortcut_route or st.session_state.route_result
    map_result = st.session_state.map_result

    if route:

        route_distance = route.get("route_distance_km")

        if route_distance is None:
            route_distance = route.get("distance_km")

        if route_distance is not None:

            st.success(
                f"المسار المحسوب: "
                f"{route_distance} كم"
            )

            c1, c2, c3 = st.columns(3)

            c1.metric(
                "مسافة الطريق",
                f"{route_distance} km",
            )

            c2.metric(
                "المسافة إلى أقرب طريق",
                f"{route.get('building_to_road_distance_m', 0)} m",
            )

            c3.metric(
                "نقاط المسار",
                route.get("number_of_nodes", 0),
            )

    if map_result:

        st.info(
            f"نتيجة GIS المعروضة: {map_result.get('tool')}"
        )

    map_object = build_map(
        layers=layers,
        selected_layers=selected_layers,
        route=route,
        map_result=map_result,
        selected_building=st.session_state.selected_building,
        truck_route=truck_route_frame,
        truck_route_mode=truck_route_mode,
        continue_after_unload=continue_after_unload,
    )

    map_data = st_folium(
        map_object,
        use_container_width=True,
        height=740,
        key="nablus_main_map",
        returned_objects=[
            "last_object_clicked",
            "last_clicked",
            "bounds",
        ],
    )

    if map_data and map_data.get("last_clicked"):

        clicked = map_data["last_clicked"]

        st.caption(
            f"آخر موقع تم اختياره: "
            f"Latitude {clicked['lat']:.6f}, "
            f"Longitude {clicked['lng']:.6f}"
        )

    st.caption(
        "استخدم قائمة الطبقات داخل الخريطة للتحكم بالعرض."
    )


# =========================================================
# CHATBOT PANEL
# =========================================================

with chat_column:

    st.markdown(
        '<div class="section-label">AI GIS ASSISTANT</div>',
        unsafe_allow_html=True,
    )

    st.subheader("🤖 مساعد نابلس الذكي")

    st.caption(
        "اسأل عن المباني والحاويات والنفايات والمسارات."
    )

    if selected_operation:
        operation_key, operation = selected_operation
        key_suffix = "_".join(map(str, operation_key))
        if st.button("ورّجيني الجولة المختارة", key="quick_trip_" + key_suffix):
            distance = operation["optimized_m"]
            description = f"{distance/1000:.2f} كم حتى الصيرفي" if distance is not None else "في وصلات متعذّرة"
            st.info(f"الجولة المرقّمة على الخريطة · {len(operation['stops'])} وقفة · {description}.")
        if st.button("كم ضل وقفة؟", key="quick_pending_" + key_suffix):
            progress = daily_status(service_date)
            values = [progress.get((*operation_key, stop["seq"])) for stop in operation["stops"]]
            st.info(f"{values.count(None)} وقفة بانتظار الجمع · {values.count('blocked')} متعذّرة · {values.count('done')} منجزة.")
        if st.button("طريق الصيرفي من آخر وقفة", key="quick_sayrafi_" + key_suffix):
            last_leg = operation["outbound"][-1]
            if "error" in last_leg:
                st.error("تعذّر حساب الطريق من آخر وقفة إلى الصيرفي.")
            else:
                st.session_state.operation_shortcut = (operation_key, last_leg)
                st.rerun()

    chat_container = st.container(height=570)

    with chat_container:

        for message in st.session_state.chat_history:

            if message["role"] not in [
                "user",
                "assistant",
            ]:
                continue

            with st.chat_message(message["role"]):

                st.markdown(
                    message.get("content", "")
                )

    question = st.chat_input(
        "اكتب سؤالك هنا..."
    )

    if question:

        st.session_state.chat_history.append({
            "role": "user",
            "content": question,
        })

        with st.spinner("🤖 المساعد يحلل بيانات GIS..."):

            try:

                answer, history, new_route, new_map_result = asyncio.run(
                    run_assistant(
                        st.session_state.chat_history[:-1],
                        question,
                        route_mode=truck_route_mode,
                    )
                )

                st.session_state.chat_history = history

                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": answer,
                })

                if new_route:
                    st.session_state.route_result = new_route

                if new_map_result:
                    st.session_state.map_result = new_map_result

            except Exception as error:

                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": f"حدث خطأ أثناء معالجة السؤال: {error}",
                })

        st.rerun()

    st.divider()

    st.markdown("**💡 أمثلة للأسئلة**")

    examples = [
        "احسب أقصر طريق إلى المبنى رقم 2219",
        "كم عدد الحاويات الموجودة؟",
        "اعرض ملخص مسارات الشاحنات",
        "ما هي المباني ذات النفايات الأعلى؟",
        "ما أقرب الحاويات للمبنى رقم 2219؟",
        "حلل تغطية الحاويات ضمن 100 متر",
    ]

    for index, example in enumerate(examples):

        if st.button(
            example,
            use_container_width=True,
            key=f"example_{index}",
        ):

            st.session_state.pending_question = example
            st.rerun()

    if "pending_question" in st.session_state:

        pending = st.session_state.pop(
            "pending_question"
        )

        st.session_state.chat_history.append({
            "role": "user",
            "content": pending,
        })

        with st.spinner("🤖 المساعد يحلل بيانات GIS..."):

            try:

                answer, history, new_route, new_map_result = asyncio.run(
                    run_assistant(
                        st.session_state.chat_history[:-1],
                        pending,
                        route_mode=truck_route_mode,
                    )
                )

                st.session_state.chat_history = history

                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": answer,
                })

                if new_route:
                    st.session_state.route_result = new_route

                if new_map_result:
                    st.session_state.map_result = new_map_result

            except Exception as error:

                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": f"حدث خطأ: {error}",
                })

        st.rerun()


# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "Nablus Waste GIS Intelligence | "
    "OpenStreetMap · GeoPandas · Folium · Streamlit · "
    "Ollama · MCP"
)
