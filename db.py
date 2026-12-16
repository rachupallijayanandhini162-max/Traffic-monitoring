import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from pymongo import ASCENDING, DESCENDING, MongoClient

from config import DATA_DIR, MONGODB_DATABASE, MONGODB_URI


CATEGORY_NAMES = ("Car", "Motorcycle", "Bus", "Truck")
SQLITE_PATH = DATA_DIR / "traffic.db"


class DatabaseConfigurationError(RuntimeError):
    pass


_client = None
_database = None
_indexes_ready = False
_client_lock = threading.Lock()
_sqlite_init_lock = threading.Lock()


@contextmanager
def _sqlite_connection():
    SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _sqlite_init_lock:
        connection = sqlite3.connect(SQLITE_PATH, timeout=10)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS detection_sessions (
                    id TEXT PRIMARY KEY,
                    source_name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_count INTEGER NOT NULL DEFAULT 0,
                    car_count INTEGER NOT NULL DEFAULT 0,
                    motorcycle_count INTEGER NOT NULL DEFAULT 0,
                    bus_count INTEGER NOT NULL DEFAULT 0,
                    truck_count INTEGER NOT NULL DEFAULT 0,
                    density TEXT NOT NULL DEFAULT 'Unknown',
                    duration_seconds REAL NOT NULL DEFAULT 0,
                    error TEXT
                );
                CREATE TABLE IF NOT EXISTS live_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    captured_at TEXT NOT NULL,
                    counts_json TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES detection_sessions(id)
                );
                CREATE INDEX IF NOT EXISTS detection_sessions_created_at
                    ON detection_sessions(created_at DESC);
                CREATE INDEX IF NOT EXISTS live_snapshots_session_captured_at
                    ON live_snapshots(session_id, captured_at DESC);
                """
            )
            connection.commit()
        except Exception:
            connection.close()
            raise

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _get_database():
    global _client, _database, _indexes_ready
    if not MONGODB_URI:
        raise DatabaseConfigurationError(
            "MongoDB is not configured. Set MONGODB_URI and restart Veyra."
        )
    with _client_lock:
        if _client is None:
            _client = MongoClient(
                MONGODB_URI,
                appname="Veyra UrbanPulse",
                serverSelectionTimeoutMS=7000,
                connectTimeoutMS=7000,
            )
            _database = _client[MONGODB_DATABASE]
        if not _indexes_ready:
            _client.admin.command("ping")
            _database["detection_sessions"].create_index(
                [("created_at", DESCENDING)]
            )
            _database["live_snapshots"].create_index(
                [("session_id", ASCENDING), ("captured_at", DESCENDING)]
            )
            _indexes_ready = True
    return _database


def init_db():
    if MONGODB_URI:
        _get_database()
        return
    with _sqlite_connection():
        pass


def _session_document(document):
    if document is None:
        return None
    result = dict(document)
    if "_id" in result:
        result["id"] = str(result.pop("_id"))
    else:
        result["id"] = str(result["id"])
    return result


def create_session(session_id, source_name, source_type):
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not MONGODB_URI:
        with _sqlite_connection() as connection:
            connection.execute(
                """
                INSERT INTO detection_sessions (id, source_name, source_type, created_at, status)
                VALUES (?, ?, ?, ?, 'processing')
                """,
                (session_id, source_name, source_type, created_at),
            )
        return
    _get_database()["detection_sessions"].insert_one(
        {
            "_id": session_id,
            "source_name": source_name,
            "source_type": source_type,
            "created_at": created_at,
            "status": "processing",
            "total_count": 0,
            "car_count": 0,
            "motorcycle_count": 0,
            "bus_count": 0,
            "truck_count": 0,
            "density": "Unknown",
            "duration_seconds": 0,
            "error": None,
        }
    )


def finish_session(session_id, counts, density, duration_seconds, status="completed", error=None):
    values = (
        sum(counts.values()),
        counts.get("Car", 0),
        counts.get("Motorcycle", 0),
        counts.get("Bus", 0),
        counts.get("Truck", 0),
        density,
        duration_seconds,
        status,
        error,
        session_id,
    )
    if not MONGODB_URI:
        with _sqlite_connection() as connection:
            connection.execute(
                """
                UPDATE detection_sessions
                SET total_count = ?, car_count = ?, motorcycle_count = ?,
                    bus_count = ?, truck_count = ?, density = ?,
                    duration_seconds = ?, status = ?, error = ?
                WHERE id = ?
                """,
                values,
            )
        return
    _get_database()["detection_sessions"].update_one(
        {"_id": session_id},
        {
            "$set": {
                "status": values[7],
                "total_count": values[0],
                "car_count": values[1],
                "motorcycle_count": values[2],
                "bus_count": values[3],
                "truck_count": values[4],
                "density": density,
                "duration_seconds": duration_seconds,
                "error": error,
            }
        },
    )


def save_live_snapshot(session_id, counts):
    captured_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not MONGODB_URI:
        with _sqlite_connection() as connection:
            connection.execute(
                """
                INSERT INTO live_snapshots (session_id, captured_at, counts_json)
                VALUES (?, ?, ?)
                """,
                (session_id, captured_at, json.dumps(counts)),
            )
        return
    _get_database()["live_snapshots"].insert_one(
        {
            "session_id": session_id,
            "captured_at": captured_at,
            "counts": dict(counts),
        }
    )


def get_session(session_id):
    if not MONGODB_URI:
        with _sqlite_connection() as connection:
            document = connection.execute(
                "SELECT * FROM detection_sessions WHERE id = ?", (session_id,)
            ).fetchone()
        return _session_document(document)
    document = _get_database()["detection_sessions"].find_one({"_id": session_id})
    return _session_document(document)


def get_sessions(limit=100):
    if limit <= 0:
        return []
    if not MONGODB_URI:
        with _sqlite_connection() as connection:
            documents = connection.execute(
                """
                SELECT * FROM detection_sessions
                ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [_session_document(document) for document in documents]
    documents = (
        _get_database()["detection_sessions"]
        .find()
        .sort("created_at", DESCENDING)
        .limit(limit)
    )
    return [_session_document(document) for document in documents]


def get_dashboard_stats():
    if not MONGODB_URI:
        with _sqlite_connection() as connection:
            summary = connection.execute(
                """
                SELECT COUNT(*) AS session_count,
                    COALESCE(SUM(total_count), 0) AS total_count,
                    COALESCE(SUM(car_count), 0) AS car_count,
                    COALESCE(SUM(motorcycle_count), 0) AS motorcycle_count,
                    COALESCE(SUM(bus_count), 0) AS bus_count,
                    COALESCE(SUM(truck_count), 0) AS truck_count
                FROM detection_sessions
                WHERE status = 'completed'
                """
            ).fetchone()
            recent = connection.execute(
                """
                SELECT * FROM detection_sessions
                WHERE status IN ('completed', 'processing')
                ORDER BY created_at DESC LIMIT 1
                """
            ).fetchone()
        recent = _session_document(recent)
        stats = dict(summary)
        stats["density"] = recent["density"] if recent else "No data"
        stats["status"] = recent["status"] if recent else "Idle"
        stats["recent_session"] = recent
        return stats
    sessions = _get_database()["detection_sessions"]
    summary = next(
        sessions.aggregate(
            [
                {"$match": {"status": "completed"}},
                {
                    "$group": {
                        "_id": None,
                        "session_count": {"$sum": 1},
                        "total_count": {"$sum": "$total_count"},
                        "car_count": {"$sum": "$car_count"},
                        "motorcycle_count": {"$sum": "$motorcycle_count"},
                        "bus_count": {"$sum": "$bus_count"},
                        "truck_count": {"$sum": "$truck_count"},
                    }
                },
            ]
        ),
        {
            "session_count": 0,
            "total_count": 0,
            "car_count": 0,
            "motorcycle_count": 0,
            "bus_count": 0,
            "truck_count": 0,
        },
    )
    recent = sessions.find_one(
        {"status": {"$in": ["completed", "processing"]}},
        sort=[("created_at", DESCENDING)],
    )
    recent = _session_document(recent)
    stats = {key: value for key, value in summary.items() if key != "_id"}
    stats["density"] = recent["density"] if recent else "No data"
    stats["status"] = recent["status"] if recent else "Idle"
    stats["recent_session"] = recent
    return stats


def get_analytics():
    sessions = get_sessions(100)
    completed = [item for item in sessions if item["status"] == "completed"]
    category_totals = {
        name: sum(item[f"{name.lower()}_count"] for item in completed)
        for name in CATEGORY_NAMES
    }
    density_totals = {
        name: sum(1 for item in completed if item["density"] == name)
        for name in ("Low Traffic", "Medium Traffic", "High Traffic")
    }
    chronological = list(reversed(completed))
    return {
        "categories": category_totals,
        "density": density_totals,
        "timeline_labels": [item["created_at"][:16].replace("T", " ") for item in chronological],
        "timeline_counts": [item["total_count"] for item in chronological],
        "sessions": sessions,
    }
