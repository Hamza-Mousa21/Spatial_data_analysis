"""Driver controls, shared daily progress and shift planning."""
from datetime import datetime
from zoneinfo import ZoneInfo

import geopandas as gpd
from shapely.geometry import Point
import streamlit as st

from gis_tools import DEPOT_NODE, find_shortest_route, transfer_access_nodes
from operations import daily_status, field_check, record_field_check, schedule_trips, update_stop

STATUS = {"done": "تم الجمع", "blocked": "تعذّر الوصول"}
MUNICIPAL_TZ = ZoneInfo("Asia/Hebron")


def _navigation(start, targets):
    coordinates = []
    meters = 0
    previous = start
    for label, node in targets:
        leg = find_shortest_route(node, previous)
        if "error" in leg:
            raise ValueError(f"تعذّر حساب وصلة إلى {label} على شبكة الطرق.")
        if leg["distance_m"]:
            points = leg["geojson"]["geometry"]["coordinates"]
            coordinates.extend(points[1:] if coordinates else points)
        meters += leg["distance_m"]
        previous = node
    if not coordinates:
        raise ValueError("أنت عند نقطة الوجهة على الشبكة.")
    return {
        "distance_km": round(meters / 1000, 3),
        "geojson": {"type": "Feature", "geometry": {"type": "LineString", "coordinates": coordinates}, "properties": {}},
    }


def render_driver(trip_key, trip, service_date):
    status = daily_status(service_date)
    entries = {stop["seq"]: status.get((*trip_key, stop["seq"])) for stop in trip["stops"]}
    remaining = [stop for stop in trip["stops"] if not entries[stop["seq"]]]
    key = (service_date, *trip_key, tuple(entries.items()))
    nav = st.session_state.get("driver_navigation")
    if nav and nav[0] != key:
        st.session_state.pop("driver_navigation")
    st.markdown("**شاشة السائق**")
    done = sum(value == "done" for value in entries.values())
    blocked = sum(value == "blocked" for value in entries.values())
    st.caption(f"{done} تم جمعها · {len(remaining)} متبقية · {blocked} تعذّر الوصول")
    if remaining:
        stop = remaining[0]
        sequence = stop["seq"]
        st.markdown(f"**الوقفة التالية · {trip['stops'].index(stop) + 1}**")
        if stop["point"]:
            lat, lon = stop["point"]
            st.link_button("افتح موقع الوقفة على الخريطة", f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=19/{lat}/{lon}")
        done_col, blocked_col = st.columns(2)
        for column, value in ((done_col, "done"), (blocked_col, "blocked")):
            if column.button(STATUS[value], key=f"driver_{trip_key}_{value}", use_container_width=True):
                update_stop(service_date, trip_key, sequence, value)
                st.rerun()
    else:
        st.info("ما ضل وقفات بانتظار الجمع. راجع الوقفات المتعذّرة قبل إغلاق الجولة.")
    recorded = [stop["seq"] for stop in trip["stops"] if entries[stop["seq"]]]
    if recorded:
        with st.expander("راجع حالات الوقفات"):
            change = st.selectbox("الوقفة المسجّلة", recorded, format_func=lambda seq: f"{seq} · {STATUS[entries[seq]]}", key=f"review_{trip_key}")
            if st.button("أعد الوقفة إلى قائمة الانتظار", key=f"reset_{trip_key}"):
                update_stop(service_date, trip_key, change, None)
                st.rerun()

    with st.expander("احسب الطريق من موقع الشاحنة"):
        st.caption("الصق إحداثيات موقع الشاحنة من خرائط الهاتف بصيغة خط العرض، خط الطول. المسار يمرّ بالوقفات المتبقية بالترتيب ثم الصيرفي.")
        position = st.text_input("إحداثيات الشاحنة", placeholder="32.22, 35.26", key=f"gps_{trip_key}")
        left, right = st.columns(2)
        to_remaining = left.button("طريق الوقفات المتبقية", key=f"remaining_{trip_key}")
        to_station = right.button("طريق الصيرفي الآن", key=f"station_{trip_key}")
        if to_remaining or to_station:
            st.session_state.pop("driver_navigation", None)
            try:
                lat, lon = (float(value.strip()) for value in position.split(","))
                if not 32.1 <= lat <= 32.35 or not 35.1 <= lon <= 35.4:
                    raise ValueError("الإحداثيات خارج منطقة نابلس.")
                point = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(32636).iloc[0]
                _, nodes, tree = transfer_access_nodes(DEPOT_NODE)
                offset, index = tree.query([point.x, point.y])
                if offset > 100:
                    raise ValueError("موقع الشاحنة يبعد أكثر من ١٠٠ متر عن الطريق المتصل.")
                targets = [(f"وقفة {stop['seq']}", stop["node"]) for stop in remaining] if to_remaining else []
                targets.append(("الصيرفي", trip["return"]["start_node"]))
                st.session_state.driver_navigation = (key, _navigation(nodes[index], targets), round(float(offset), 1))
            except (ValueError, KeyError) as error:
                st.error(str(error))
        nav = st.session_state.get("driver_navigation")
        if nav and nav[0] == key:
            st.success(f"مسار الشاحنة {nav[1]['distance_km']:.2f} كم · ربط موقعها بالطريق على بُعد {nav[2]} م.")
            if st.button("أخفِ مسار الموقع الحالي", key=f"clear_nav_{trip_key}"):
                st.session_state.pop("driver_navigation")
                st.rerun()
            return nav[1]
    return None


def render_dispatch(service_date, transfer_routes):
    with st.expander("لوحة المشرف وجدولة الشاحنات"):
        if st.button("حدّث تقدم اليوم"):
            st.rerun()
        status = daily_status(service_date)
        done = sum(value == "done" for value in status.values())
        blocked = sum(value == "blocked" for value in status.values())
        total = int(transfer_routes["stops"].sum())
        st.caption(f"{done} تم جمعها · {blocked} تعذّر الوصول · {total-done-blocked} متبقية")
        if status:
            st.dataframe([
                {"الشاحنة": truck, "الموجة": wave, "الرحلة": trip, "الوقفة الأصلية": seq, "الحالة": STATUS[value]}
                for (truck, wave, trip, seq), value in sorted(status.items())
            ], hide_index=True)
        a, b, c = st.columns(3)
        fleet = a.number_input("الشاحنات المتوفرة", min_value=1, max_value=175, value=58)
        hours = b.number_input("ساعات الوردية", min_value=1.0, max_value=24.0, value=8.0, step=.5)
        reserve = c.number_input("دقائق احتياط لكل شاحنة", min_value=0, max_value=int(hours*60)-1, value=0)
        st.caption("الجدولة تقديرية لكل وردية. كل رحلة تشمل الانطلاق من البلدية، والجمع، والتفريغ في الصيرفي، والعودة. أوقات بدء الرحلات محسوبة من بداية الوردية.")
        try:
            vehicles, backlog = schedule_trips(fleet, int(hours * 60), reserve)
        except (OSError, ValueError) as error:
            st.error(f"تعذّر إعداد الجدول: {error}")
            return
        rows = [
            {"المركبة المتاحة": vehicle["vehicle"], "مرجع الرحلة": f"{trip['truck']}/{trip['wave']}/{trip['trip']}",
             "بداية + دقيقة": trip["start"], "نهاية + دقيقة": trip["end"], "مدة تقديرية": trip["minutes"]}
            for vehicle in vehicles for trip in vehicle["trips"]
        ]
        st.write(f"{len(rows)} رحلة موزّعة · {len(backlog)} رحلة خارج سعة الوردية")
        st.dataframe(rows, hide_index=True)
        if backlog:
            st.warning("الرحلات التالية بحاجة لسعة وردية إضافية.")
            st.dataframe(backlog, hide_index=True)


def render_field_checks(station_label, proposed):
    with st.expander("سجل التحقق الميداني لنقاط الدخول والتحميل"):
        st.caption("التأكيد يُسجّل بعد المعاينة. سجّل في الملاحظة صلاحية دخول وتوقف الشاحنة وأي تعديل مطلوب على الخريطة.")
        targets = {"sayrafi": station_label}
        targets.update({
            f"access:{stop['original_node']}:{stop['node']}":
            f"نقطة التحميل {stop['node']} · {stop['offset']} م عن العقدة الأصلية"
            for stop in proposed
        })
        target = st.selectbox("النقطة", list(targets), format_func=targets.get)
        saved = field_check(target)
        if saved:
            st.write(("مؤكدة ميدانيًا" if saved[0] == "confirmed" else "بحاجة لمراجعة") + " · " + saved[1])
        else:
            st.info("لسه ما في تحقق ميداني مسجّل لهالنقطة.")
        with st.form(f"field_{target}"):
            note = st.text_input("ملاحظة المعاينة", max_chars=500)
            verdict = st.radio("النتيجة", ["needs_review", "confirmed"],
                               format_func=lambda value: "مؤكدة ميدانيًا" if value == "confirmed" else "بحاجة لمراجعة")
            if st.form_submit_button("احفظ نتيجة المعاينة"):
                try:
                    record_field_check(target, verdict, note)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
