from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "progress.db"
HOST = "0.0.0.0"
PORT = 8000


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS progress (
                sync_key TEXT NOT NULL,
                track_id TEXT NOT NULL,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (sync_key, track_id)
            )
            """
        )
        conn.commit()


def normalize_sync_key(value: str | None) -> str:
    key = (value or "").strip()
    return key or "default"


def read_json_body(handler: SimpleHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length) if length else b"{}"
    try:
        body = json.loads(raw.decode("utf-8") or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON body") from exc

    if not isinstance(body, dict):
        raise ValueError("JSON body must be an object")
    return body


def fetch_track(sync_key: str, track_id: str) -> dict | None:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT payload, updated_at FROM progress WHERE sync_key = ? AND track_id = ?",
            (sync_key, track_id),
        ).fetchone()

    if not row:
        return None

    return {
        "trackId": track_id,
        "data": json.loads(row[0]),
        "updatedAt": row[1],
    }


def save_track(sync_key: str, track_id: str, payload: dict) -> dict:
    updated_at = utc_now()
    payload_json = json.dumps(payload)

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO progress (sync_key, track_id, payload, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(sync_key, track_id)
            DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
            """,
            (sync_key, track_id, payload_json, updated_at),
        )
        conn.commit()

    return {
        "trackId": track_id,
        "data": payload,
        "updatedAt": updated_at,
    }


def fetch_bundle(sync_key: str) -> dict:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT track_id, payload, updated_at FROM progress WHERE sync_key = ?",
            (sync_key,),
        ).fetchall()

    tracks = {}
    updated_at = None
    for track_id, payload, row_updated_at in rows:
        tracks[track_id] = json.loads(payload)
        if updated_at is None or row_updated_at > updated_at:
            updated_at = row_updated_at

    return {
        "syncKey": sync_key,
        "tracks": tracks,
        "updatedAt": updated_at,
    }


def save_bundle(sync_key: str, tracks: dict) -> dict:
    updated_at = utc_now()
    with sqlite3.connect(DB_PATH) as conn:
        for track_id, payload in tracks.items():
            conn.execute(
                """
                INSERT INTO progress (sync_key, track_id, payload, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(sync_key, track_id)
                DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
                """,
                (sync_key, track_id, json.dumps(payload), updated_at),
            )
        conn.commit()

    return {
        "syncKey": sync_key,
        "tracks": tracks,
        "updatedAt": updated_at,
    }


class LearningHubHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status: int, message: str) -> None:
        self.send_json(status, {"error": message})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path == "/api/health":
            self.send_json(200, {"status": "ok"})
            return

        if parsed.path == "/api/progress_bundle":
            sync_key = normalize_sync_key(parse_qs(parsed.query).get("sync_key", ["default"])[0])
            self.send_json(200, fetch_bundle(sync_key))
            return

        if parsed.path.startswith("/api/progress/"):
            sync_key = normalize_sync_key(parse_qs(parsed.query).get("sync_key", ["default"])[0])
            track_id = unquote(parsed.path.rsplit("/", 1)[-1]).strip()
            if not track_id:
                self.send_error_json(400, "Track id is required")
                return

            payload = fetch_track(sync_key, track_id)
            if payload is None:
                self.send_error_json(404, "Progress not found")
                return

            self.send_json(200, payload)
            return

        if parsed.path in {"", "/"}:
            self.path = "/index.html"
        else:
            self.path = parsed.path
        super().do_GET()

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        try:
            body = read_json_body(self)
        except ValueError as exc:
            self.send_error_json(400, str(exc))
            return

        if parsed.path == "/api/progress_bundle":
            sync_key = normalize_sync_key(parse_qs(parsed.query).get("sync_key", ["default"])[0])
            tracks = body.get("tracks")
            if not isinstance(tracks, dict):
                self.send_error_json(400, "tracks must be an object")
                return

            self.send_json(200, save_bundle(sync_key, tracks))
            return

        if parsed.path.startswith("/api/progress/"):
            sync_key = normalize_sync_key(parse_qs(parsed.query).get("sync_key", ["default"])[0])
            track_id = unquote(parsed.path.rsplit("/", 1)[-1]).strip()
            payload = body.get("data")
            if not track_id:
                self.send_error_json(400, "Track id is required")
                return
            if not isinstance(payload, dict):
                self.send_error_json(400, "data must be an object")
                return

            self.send_json(200, save_track(sync_key, track_id, payload))
            return

        self.send_error_json(404, "Not found")


def main() -> None:
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), LearningHubHandler)
    print(f"Serving Learning Hub on http://127.0.0.1:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
