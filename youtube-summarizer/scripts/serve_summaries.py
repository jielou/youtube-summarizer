#!/usr/bin/env python3
"""Serve local YouTube summaries to the companion Chrome extension.

The server is deliberately read-only and binds to loopback by default. It does
not change the existing static HTML workflow: it merely indexes the same
``videos/**/summary.json`` files used by ``generate_html.py``.

Usage:
    python3 youtube-summarizer/scripts/serve_summaries.py --videos-dir ./videos
"""

import argparse
import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse


VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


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
                    "text": str(point.get("text", "")),
                })
        sections.append({
            "time": section["time"],
            "title": str(section.get("title", "Untitled section")),
            "summary": str(section.get("summary", "")),
            "key_points": key_points,
        })

    return {
        "video_id": video_id,
        "title": str(data.get("title", summary_path.parent.name)),
        "video_url": str(data.get("video_url", "")),
        "duration": str(data.get("duration", "")),
        "summary_date": str(data.get("summary_date", "")),
        "tags": [str(tag) for tag in data.get("tags", []) if isinstance(tag, str)],
        "themes": [
            {"name": str(theme.get("name", "")), "description": str(theme.get("description", ""))}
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


def make_handler(index: SummaryIndex):
    class SummaryHandler(BaseHTTPRequestHandler):
        def _json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            # The process listens on loopback only; extension IDs change in
            # developer mode, so a fixed chrome-extension origin is not viable.
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            if self.path == "/health":
                self._json(HTTPStatus.OK, {"ok": True, "videos_dir": str(index.videos_dir)})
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
    server = ThreadingHTTPServer((args.host, args.port), make_handler(SummaryIndex(videos_dir)))
    print(f"YouTube Summary Bridge listening on http://{args.host}:{args.port}")
    print(f"Reading summaries from: {videos_dir}")
    print("Press Ctrl-C to stop. The server is read-only and reachable only from this Mac.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping YouTube Summary Bridge.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
