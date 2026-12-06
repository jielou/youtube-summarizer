#!/usr/bin/env python3
"""Serve local YouTube summaries and watch progress to the Chrome extension.

The server binds to loopback by default. Summary files remain read-only; the
only mutable file is ``videos/watch-progress.json``, which stores validated
playback state shared by the extension and the generated dashboard.

Usage:
    python3 youtube-summarizer/scripts/serve_summaries.py --videos-dir ./videos
"""

import argparse
import json
import os
import re
import tempfile
import threading
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse


VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
WATCH_STATUSES = {"not_started", "in_progress", "completed"}
STARTED_SECONDS = 10 * 60
MAX_PROGRESS_DELTA_SECONDS = 60


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def default_watch_progress(video_id: str) -> dict[str, Any]:
    return {
        "video_id": video_id,
        "status": "not_started",
        "watched_seconds": 0.0,
        "last_position_seconds": 0.0,
        "duration_seconds": 0.0,
        "updated_at": "",
        "completed_at": None,
        "manual_status": None,
    }


def finite_number(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    number = float(value)
    if number != number or number in {float("inf"), float("-inf")}:
        return default
    return number


class WatchProgressStore:
    """Thread-safe, atomic persistence for the local watch-state database."""

    def __init__(self, path: Path):
        self.path = path.resolve()
        self._lock = threading.Lock()

    def _read_unlocked(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema_version": 1, "videos": {}}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"schema_version": 1, "videos": {}}
        videos = data.get("videos", {}) if isinstance(data, dict) else {}
        return {"schema_version": 1, "videos": videos if isinstance(videos, dict) else {}}

    def _write_unlocked(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary_name = tempfile.mkstemp(prefix=f".{self.path.name}.", dir=self.path.parent)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as temporary:
                json.dump(data, temporary, ensure_ascii=False, indent=2)
                temporary.write("\n")
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_name, self.path)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise

    def all(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            data = self._read_unlocked()
        return {
            video_id: self._normalize(video_id, progress)
            for video_id, progress in data["videos"].items()
            if VIDEO_ID_RE.fullmatch(video_id) and isinstance(progress, dict)
        }

    def get(self, video_id: str) -> dict[str, Any]:
        if not VIDEO_ID_RE.fullmatch(video_id):
            raise ValueError("invalid_video_id")
        with self._lock:
            progress = self._read_unlocked()["videos"].get(video_id, {})
        return self._normalize(video_id, progress)

    def update(self, video_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not VIDEO_ID_RE.fullmatch(video_id):
            raise ValueError("invalid_video_id")
        action = payload.get("action")
        if action not in {"progress", "mark_complete", "mark_incomplete", "reset", "set_status"}:
            raise ValueError("invalid_action")

        with self._lock:
            data = self._read_unlocked()
            current = self._normalize(video_id, data["videos"].get(video_id, {}))
            now = utc_now()

            if action == "reset":
                current = default_watch_progress(video_id)
                current["updated_at"] = now
            elif action == "set_status":
                requested_status = payload.get("status")
                if requested_status not in WATCH_STATUSES:
                    raise ValueError("invalid_status")
                if requested_status == "not_started":
                    current = default_watch_progress(video_id)
                else:
                    current["status"] = requested_status
                    current["manual_status"] = requested_status
                    current["completed_at"] = now if requested_status == "completed" else None
                current["updated_at"] = now
            elif action == "mark_complete":
                current["status"] = "completed"
                current["completed_at"] = now
                current["manual_status"] = "completed"
                current["updated_at"] = now
            elif action == "mark_incomplete":
                current["status"] = "in_progress" if current["watched_seconds"] >= STARTED_SECONDS else "not_started"
                current["completed_at"] = None
                current["manual_status"] = None
                current["updated_at"] = now
            else:
                delta = max(0.0, min(MAX_PROGRESS_DELTA_SECONDS, finite_number(payload.get("played_seconds"))))
                position = max(0.0, finite_number(payload.get("position_seconds"), current["last_position_seconds"]))
                duration = max(0.0, finite_number(payload.get("duration_seconds"), current["duration_seconds"]))
                if duration:
                    position = min(position, duration)
                current["watched_seconds"] += delta
                if duration:
                    current["watched_seconds"] = min(current["watched_seconds"], duration)
                current["last_position_seconds"] = position
                current["duration_seconds"] = duration

                if payload.get("completed") is True:
                    current["status"] = "completed"
                    current["completed_at"] = current["completed_at"] or now
                    current["manual_status"] = None
                elif current["manual_status"] in WATCH_STATUSES:
                    current["status"] = current["manual_status"]
                elif current["status"] != "completed":
                    current["status"] = "in_progress" if current["watched_seconds"] >= STARTED_SECONDS else "not_started"
                    current["completed_at"] = None
                current["updated_at"] = now

            data["videos"][video_id] = current
            self._write_unlocked(data)
        return current

    @staticmethod
    def _normalize(video_id: str, value: Any) -> dict[str, Any]:
        source = value if isinstance(value, dict) else {}
        progress = default_watch_progress(video_id)
        progress["watched_seconds"] = max(0.0, finite_number(source.get("watched_seconds")))
        progress["last_position_seconds"] = max(0.0, finite_number(source.get("last_position_seconds")))
        progress["duration_seconds"] = max(0.0, finite_number(source.get("duration_seconds")))
        if progress["duration_seconds"]:
            progress["watched_seconds"] = min(progress["watched_seconds"], progress["duration_seconds"])
            progress["last_position_seconds"] = min(progress["last_position_seconds"], progress["duration_seconds"])
        status = source.get("status")
        progress["status"] = status if status in WATCH_STATUSES else (
            "in_progress" if progress["watched_seconds"] >= STARTED_SECONDS else "not_started"
        )
        progress["updated_at"] = str(source.get("updated_at", ""))
        completed_at = source.get("completed_at")
        progress["completed_at"] = str(completed_at) if completed_at else None
        manual_status = source.get("manual_status")
        progress["manual_status"] = manual_status if manual_status in WATCH_STATUSES else None
        return progress


def video_id_from_url(value: str) -> Optional[str]:
    """Return a YouTube video id from the URL formats supported by this skill."""
    if not isinstance(value, str):
        return None
    if VIDEO_ID_RE.fullmatch(value):
        return value

    parsed = urlparse(value)
    host = parsed.netloc.lower().removeprefix("www.")
    candidate = ""
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/")[0]
    elif host.endswith("youtube.com"):
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [""])[0]
        else:
            parts = [part for part in parsed.path.split("/") if part]
            if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live"}:
                candidate = parts[1]
    return candidate if VIDEO_ID_RE.fullmatch(candidate) else None


def summary_text(data: dict[str, Any], field: str, default: str = "") -> str:
    for key in (field, f"{field}_zh"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return default


def normalized_summary(data: dict[str, Any], summary_path: Path) -> Optional[dict[str, Any]]:
    """Expose only the schema fields the extension needs, never arbitrary files."""
    video_id = data.get("video_id") or video_id_from_url(data.get("video_url", ""))
    if not isinstance(video_id, str) or not VIDEO_ID_RE.fullmatch(video_id):
        return None

    sections = []
    for section in data.get("sections", []):
        if not isinstance(section, dict) or not isinstance(section.get("time"), str):
            continue
        key_points = []
        for point in section.get("key_points", []):
            if isinstance(point, dict) and isinstance(point.get("time"), str):
                key_points.append({
                    "time": point["time"],
                    "text": summary_text(point, "text"),
                    "text_zh": str(point.get("text_zh") or ""),
                })
        sections.append({
            "time": section["time"],
            "title": summary_text(section, "title", "Untitled section"),
            "title_zh": str(section.get("title_zh") or ""),
            "summary": summary_text(section, "summary"),
            "summary_zh": str(section.get("summary_zh") or ""),
            "key_points": key_points,
        })

    return {
        "video_id": video_id,
        "title": summary_text(data, "title", summary_path.parent.name),
        "title_zh": str(data.get("title_zh") or ""),
        "video_url": str(data.get("video_url", "")),
        "duration": str(data.get("duration", "")),
        "summary_date": str(data.get("summary_date", "")),
        "tags": [str(tag) for tag in data.get("tags", []) if isinstance(tag, str)],
        "themes": [
            {
                "name": summary_text(theme, "name"),
                "name_zh": str(theme.get("name_zh") or ""),
                "description": summary_text(theme, "description"),
                "description_zh": str(theme.get("description_zh") or ""),
            }
            for theme in data.get("themes", [])
            if isinstance(theme, dict)
        ],
        "sections": sections,
        "source_path": str(summary_path),
    }


class SummaryIndex:
    def __init__(self, videos_dir: Path):
        self.videos_dir = videos_dir.resolve()

    def find(self, video_id: str) -> Optional[dict[str, Any]]:
        """Scan on demand so newly generated summaries are immediately available."""
        if not VIDEO_ID_RE.fullmatch(video_id) or not self.videos_dir.is_dir():
            return None
        matches = []
        for summary_path in self.videos_dir.rglob("summary.json"):
            try:
                data = json.loads(summary_path.read_text(encoding="utf-8"))
                summary = normalized_summary(data, summary_path)
                if summary and summary["video_id"] == video_id:
                    matches.append(summary)
            except (OSError, json.JSONDecodeError):
                continue
        if not matches:
            return None
        # Multiple summaries of the same video are possible; prefer the newest.
        return max(matches, key=lambda item: (item["summary_date"], item["source_path"]))


def make_handler(index: SummaryIndex, progress_store: Optional[WatchProgressStore] = None):
    progress_store = progress_store or WatchProgressStore(index.videos_dir / "watch-progress.json")

    class SummaryHandler(BaseHTTPRequestHandler):
        def _json(self, status: HTTPStatus, payload: dict[str, Any], origin: str = "*") -> None:
            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(encoded)

        def _is_local_dashboard_origin(self, origin: str) -> bool:
            if origin == "null":
                return True  # Static file:// dashboard pages have an opaque origin.
            parsed = urlparse(origin)
            return parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}

        def _write_origin(self) -> Optional[str]:
            origin = self.headers.get("Origin", "")
            if origin and not origin.startswith("chrome-extension://") and not self._is_local_dashboard_origin(origin):
                return None
            if self.headers.get("X-YouTube-Summary-Sync") != "1":
                return None
            return origin or "*"

        def do_OPTIONS(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            origin = self.headers.get("Origin", "")
            if origin and not origin.startswith("chrome-extension://") and not self._is_local_dashboard_origin(origin):
                self._json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "write_origin_forbidden"})
                return
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Access-Control-Allow-Origin", origin or "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-YouTube-Summary-Sync")
            self.send_header("Access-Control-Max-Age", "600")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            if self.path == "/health":
                self._json(HTTPStatus.OK, {"ok": True, "videos_dir": str(index.videos_dir)})
                return
            progress_prefix = "/api/v1/watch-progress"
            if self.path.split("?", 1)[0] == progress_prefix:
                self._json(HTTPStatus.OK, {"ok": True, "videos": progress_store.all()})
                return
            if self.path.startswith(progress_prefix + "/"):
                video_id = self.path[len(progress_prefix) + 1:].split("?", 1)[0]
                if VIDEO_ID_RE.fullmatch(video_id):
                    self._json(HTTPStatus.OK, {"ok": True, "progress": progress_store.get(video_id)})
                else:
                    self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_video_id"})
                return
            prefix = "/api/v1/summaries/"
            if self.path.startswith(prefix):
                video_id = self.path[len(prefix):].split("?", 1)[0]
                summary = index.find(video_id)
                if summary:
                    self._json(HTTPStatus.OK, {"ok": True, "summary": summary})
                elif VIDEO_ID_RE.fullmatch(video_id):
                    self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "summary_not_found"})
                else:
                    self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_video_id"})
                return
            self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            progress_prefix = "/api/v1/watch-progress/"
            if not self.path.startswith(progress_prefix):
                self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
                return
            origin = self._write_origin()
            if origin is None:
                self._json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "write_forbidden"})
                return
            video_id = self.path[len(progress_prefix):].split("?", 1)[0]
            if not VIDEO_ID_RE.fullmatch(video_id):
                self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_video_id"}, origin)
                return
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                content_length = 0
            if content_length <= 0 or content_length > 4096:
                self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_content_length"}, origin)
                return
            try:
                payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("invalid_payload")
                progress = progress_store.update(video_id, payload)
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_json"}, origin)
                return
            except ValueError as error:
                self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(error)}, origin)
                return
            self._json(HTTPStatus.OK, {"ok": True, "progress": progress}, origin)

        def log_message(self, format: str, *args: Any) -> None:
            print(f"[summary-bridge] {self.address_string()} - {format % args}")

    return SummaryHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve local summaries to the YouTube Summary extension")
    parser.add_argument("--videos-dir", default="videos", help="Directory containing generated video summaries (default: ./videos)")
    parser.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1", "localhost"], help="Loopback host only")
    parser.add_argument("--port", type=int, default=8765, help="Local port (default: 8765)")
    args = parser.parse_args()

    videos_dir = Path(args.videos_dir).expanduser().resolve()
    if not videos_dir.exists():
        parser.error(f"videos directory does not exist: {videos_dir}")
    index = SummaryIndex(videos_dir)
    progress_store = WatchProgressStore(videos_dir / "watch-progress.json")
    server = ThreadingHTTPServer((args.host, args.port), make_handler(index, progress_store))
    print(f"YouTube Summary Bridge listening on http://{args.host}:{args.port}")
    print(f"Reading summaries from: {videos_dir}")
    print(f"Watch progress file: {progress_store.path}")
    print("Press Ctrl-C to stop. Summary files remain read-only; watch progress stays on this Mac.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping YouTube Summary Bridge.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
