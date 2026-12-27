"""
database.py - SQLite database layer for StreamNet.

Manages two tables:
1. videos: Stores metadata about uploaded video files.
2. streaming_events: Logs actual HTTP streaming and upload events so the
   dashboard can compute real statistics (no fabricated data).

All SQL queries use parameterized placeholders (?) to prevent SQL injection.
"""

from datetime import datetime, timedelta, timezone
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.path.join(BASE_DIR, "database")
DB_PATH = os.path.join(DB_DIR, "streamnet.db")


def get_connection():
    """Open a SQLite connection with row access by column name."""
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """Create database tables if they do not already exist."""
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS videos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                category TEXT NOT NULL DEFAULT 'General',
                filename TEXT NOT NULL UNIQUE,
                thumbnail TEXT DEFAULT '',
                file_size INTEGER NOT NULL DEFAULT 0,
                upload_date TEXT NOT NULL,
                duration TEXT DEFAULT 'N/A'
            );

            CREATE TABLE IF NOT EXISTS streaming_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id INTEGER,
                event_type TEXT NOT NULL,
                bytes_sent INTEGER NOT NULL DEFAULT 0,
                client_ip TEXT DEFAULT 'unknown',
                response_time_ms REAL DEFAULT 0.0,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_events_timestamp
                ON streaming_events(timestamp);
            CREATE INDEX IF NOT EXISTS idx_events_video_id
                ON streaming_events(video_id);
            """
        )
        conn.commit()
    finally:
        conn.close()


def _utc_now_iso():
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add_video(title, description, category, filename, thumbnail, file_size, duration="N/A"):
    """Insert a new video record and return its generated ID."""
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO videos (
                title, description, category, filename,
                thumbnail, file_size, upload_date, duration
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                description,
                category,
                filename,
                thumbnail,
                int(file_size),
                _utc_now_iso(),
                duration or "N/A",
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def get_videos(search="", category="", sort="newest", limit=None):
    """Fetch videos with optional title search, category filter, and sorting."""
    query = "SELECT * FROM videos WHERE 1=1"
    params = []

    if search:
        query += " AND (LOWER(title) LIKE ? OR LOWER(description) LIKE ?)"
        term = f"%{search.strip().lower()}%"
        params.extend([term, term])

    if category and category.lower() != "all":
        query += " AND LOWER(category) = ?"
        params.append(category.strip().lower())

    if sort == "oldest":
        query += " ORDER BY upload_date ASC, id ASC"
    else:
        query += " ORDER BY upload_date DESC, id DESC"

    if limit is not None:
        query += " LIMIT ?"
        params.append(int(limit))

    conn = get_connection()
    try:
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_video_by_id(video_id):
    """Fetch a single video by its integer ID, or None if not found."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_related_videos(video_id, category, limit=4):
    """Fetch related videos (preferring the same category, excluding current video)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT * FROM videos
            WHERE id != ?
            ORDER BY CASE WHEN LOWER(category) = LOWER(?) THEN 0 ELSE 1 END,
                     upload_date DESC, id DESC
            LIMIT ?
            """,
            (video_id, category, int(limit)),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_categories():
    """Return a sorted list of distinct categories currently in the database."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT DISTINCT category FROM videos ORDER BY category ASC"
        ).fetchall()
        return [row["category"] for row in rows if row["category"]]
    finally:
        conn.close()


def log_streaming_event(video_id, event_type, bytes_sent=0, client_ip="unknown", response_time_ms=0.0):
    """Record a real streaming or upload event for dashboard analytics."""
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO streaming_events (
                video_id, event_type, bytes_sent, client_ip, response_time_ms, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                video_id,
                event_type,
                int(bytes_sent),
                client_ip,
                round(float(response_time_ms), 2),
                _utc_now_iso(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_dashboard_stats():
    """
    Compute real dashboard statistics from SQLite records.

    Active playback sessions are estimated as distinct (client_ip, video_id) pairs
    that made a streaming request (partial_206 or full_200) within the last 5 minutes.
    """
    cutoff_iso = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(timespec="seconds")
    conn = get_connection()
    try:
        total_videos = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        total_storage_bytes = conn.execute(
            "SELECT COALESCE(SUM(file_size), 0) FROM videos"
        ).fetchone()[0]

        stream_summary = conn.execute(
            """
            SELECT
                COUNT(*) AS total_requests,
                COALESCE(SUM(bytes_sent), 0) AS total_bytes,
                COALESCE(AVG(response_time_ms), 0.0) AS avg_response_ms,
                SUM(CASE WHEN event_type = 'partial_206' THEN 1 ELSE 0 END) AS range_206_count,
                SUM(CASE WHEN event_type = 'full_200' THEN 1 ELSE 0 END) AS full_200_count,
                SUM(CASE WHEN event_type = 'invalid_416' THEN 1 ELSE 0 END) AS invalid_416_count
            FROM streaming_events
            WHERE event_type IN ('partial_206', 'full_200', 'invalid_416')
            """
        ).fetchone()

        active_sessions = conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT DISTINCT client_ip, video_id
                FROM streaming_events
                WHERE event_type IN ('partial_206', 'full_200')
                  AND timestamp >= ?
            )
            """,
            (cutoff_iso,),
        ).fetchone()[0]

        recent_events = conn.execute(
            """
            SELECT e.id, e.video_id, e.event_type, e.bytes_sent,
                   e.client_ip, e.response_time_ms, e.timestamp,
                   COALESCE(v.title, 'Deleted Video') AS video_title
            FROM streaming_events e
            LEFT JOIN videos v ON v.id = e.video_id
            ORDER BY e.id DESC
            LIMIT 10
            """
        ).fetchall()

        per_video_stats = conn.execute(
            """
            SELECT v.id, v.title, v.category,
                   COUNT(e.id) AS request_count,
                   COALESCE(SUM(e.bytes_sent), 0) AS bytes_transferred
            FROM videos v
            LEFT JOIN streaming_events e
              ON e.video_id = v.id
             AND e.event_type IN ('partial_206', 'full_200')
            GROUP BY v.id
            ORDER BY request_count DESC, v.id DESC
            LIMIT 6
            """
        ).fetchall()

        return {
            "total_videos": total_videos,
            "total_storage_bytes": int(total_storage_bytes),
            "total_streaming_requests": int(stream_summary["total_requests"] or 0),
            "total_bytes_transferred": int(stream_summary["total_bytes"] or 0),
            "avg_response_time_ms": round(float(stream_summary["avg_response_ms"] or 0.0), 2),
            "range_206_count": int(stream_summary["range_206_count"] or 0),
            "full_200_count": int(stream_summary["full_200_count"] or 0),
            "invalid_416_count": int(stream_summary["invalid_416_count"] or 0),
            "active_sessions": int(active_sessions or 0),
            "active_session_window_minutes": 5,
            "recent_events": [dict(row) for row in recent_events],
            "per_video_stats": [dict(row) for row in per_video_stats],
        }
    finally:
        conn.close()
