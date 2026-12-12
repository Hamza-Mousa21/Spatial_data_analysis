"""Local operations records and shift allocation for the Sayrafi collection plan."""
from contextlib import contextmanager
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

from gis_tools import TRANSFER_GPKG_PATH

ESTIMATE_PATH = TRANSFER_GPKG_PATH.with_name("transfer_shift_estimates.json")
DB_PATH = Path(os.getenv("NABLUS_OPERATIONS_DB", str(Path.home() / ".local" / "share" / "nablus-waste" / "operations.sqlite3")))


@contextmanager
def database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    connection = sqlite3.connect(DB_PATH, timeout=5)
    try:
        with connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS stop_status (
                    service_date TEXT, truck INTEGER, wave INTEGER, trip INTEGER, seq INTEGER,
                    status TEXT NOT NULL, updated_at TEXT NOT NULL,
                    PRIMARY KEY (service_date, truck, wave, trip, seq)
                );
                CREATE TABLE IF NOT EXISTS field_checks (
                    target TEXT PRIMARY KEY, status TEXT NOT NULL,
                    note TEXT NOT NULL, updated_at TEXT NOT NULL
                );
            """)
            yield connection
    finally:
        connection.close()


def update_stop(service_date, trip_key, sequence, status):
    date.fromisoformat(service_date)
    if status not in {"done", "blocked", None}:
        raise ValueError("حالة الوقفة غير صالحة.")
    with sqlite3.connect(TRANSFER_GPKG_PATH) as source:
        if not source.execute(
            "SELECT 1 FROM route_stops WHERE truck=? AND wave=? AND trip=? AND seq=?",
            (*trip_key, sequence),
        ).fetchone():
            raise ValueError("الوقفة غير موجودة.")
    key = (service_date, *trip_key, sequence)
    with database() as db:
        if status is None:
            db.execute("DELETE FROM stop_status WHERE (service_date,truck,wave,trip,seq)=(?,?,?,?,?)", key)
        else:
            db.execute("""
                INSERT INTO stop_status VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(service_date, truck, wave, trip, seq)
                DO UPDATE SET status=excluded.status, updated_at=excluded.updated_at
            """, (*key, status, datetime.now(timezone.utc).isoformat()))


def daily_status(service_date):
    date.fromisoformat(service_date)
    with database() as db:
        rows = db.execute(
            "SELECT truck,wave,trip,seq,status FROM stop_status WHERE service_date=?", (service_date,)
        ).fetchall()
    return {tuple(row[:4]): row[4] for row in rows}


def field_check(target):
    with database() as db:
        return db.execute("SELECT status,note,updated_at FROM field_checks WHERE target=?", (target,)).fetchone()


def record_field_check(target, status, note):
    if status not in {"confirmed", "needs_review"} or not note.strip():
        raise ValueError("اكتب ملاحظة ميدانية وحدد الحالة.")
    with database() as db:
        db.execute("""
            INSERT INTO field_checks VALUES (?,?,?,?)
            ON CONFLICT(target) DO UPDATE SET status=excluded.status,note=excluded.note,updated_at=excluded.updated_at
        """, (target, status, note.strip(), datetime.now(timezone.utc).isoformat()))


def schedule_trips(fleet_size, shift_minutes, reserve_minutes=0):
    if fleet_size < 1 or shift_minutes <= reserve_minutes or reserve_minutes < 0:
        raise ValueError("أدخل عدد شاحنات موجبًا ووقت احتياط أقل من الوردية.")
    route_data = json.loads(ESTIMATE_PATH.read_text())
    usable_minutes = shift_minutes - reserve_minutes
    vehicles = [{"vehicle": index+1, "used": 0, "trips": []} for index in range(fleet_size)]
    backlog = []
    # Longest trips first, then fill the most occupied available shift.
    for route in sorted(route_data, key=lambda item: -item["minutes"]):
        candidates = [vehicle for vehicle in vehicles if vehicle["used"] + route["minutes"] <= usable_minutes]
        if not candidates:
            backlog.append(route)
            continue
        vehicle = max(candidates, key=lambda item: item["used"])
        vehicle["trips"].append({**route, "start": vehicle["used"], "end": vehicle["used"]+route["minutes"]})
        vehicle["used"] += route["minutes"]
    return vehicles, backlog
