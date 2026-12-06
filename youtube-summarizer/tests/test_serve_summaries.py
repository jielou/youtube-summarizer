import importlib.util
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "serve_summaries.py"
SPEC = importlib.util.spec_from_file_location("serve_summaries", SCRIPT)
serve_summaries = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(serve_summaries)


class SummaryBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.videos = Path(self.temp_dir.name) / "videos"
        summary_dir = self.videos / "2026" / "08" / "example"
        summary_dir.mkdir(parents=True)
        (summary_dir / "summary.json").write_text(json.dumps({
            "title": "A local test video",
            "video_id": "dQw4w9WgXcQ",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "duration": "00:03:33",
            "summary_date": "2026-08-17",
            "tags": ["Test"],
            "themes": [{"name": "Theme", "description": "A test theme"}],
            "sections": [{"time": "00:00:00", "title": "Start", "summary": "Beginning", "key_points": [{"time": "00:00:12", "text": "First point"}]}]
        }), encoding="utf-8")
        self.progress_store = serve_summaries.WatchProgressStore(self.videos / "watch-progress.json")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_finds_and_normalizes_summary(self):
        summary = serve_summaries.SummaryIndex(self.videos).find("dQw4w9WgXcQ")
        self.assertEqual(summary["title"], "A local test video")
        self.assertEqual(summary["sections"][0]["key_points"][0]["time"], "00:00:12")

    def test_uses_youtube_url_when_video_id_is_missing(self):
        data = {"video_url": "https://youtu.be/dQw4w9WgXcQ", "sections": []}
        summary = serve_summaries.normalized_summary(data, self.videos / "summary.json")
        self.assertEqual(summary["video_id"], "dQw4w9WgXcQ")

    def test_api_preserves_chinese_and_falls_back_when_english_is_blank(self):
        path = next(self.videos.rglob("summary.json"))
        data = {
            "video_id": "dQw4w9WgXcQ", "title": "", "title_zh": "中文标题",
            "themes": [{"name": " ", "name_zh": "主题", "description_zh": "描述"}],
            "sections": [{
                "time": "00:00:00", "title": "", "title_zh": "章节",
                "summary": " ", "summary_zh": "摘要",
                "key_points": [{"time": "00:00:12", "text": "", "text_zh": "要点"}],
            }],
        }
        path.write_text(json.dumps(data), encoding="utf-8")
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            serve_summaries.make_handler(serve_summaries.SummaryIndex(self.videos), self.progress_store),
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        try:
            connection.request("GET", "/api/v1/summaries/dQw4w9WgXcQ")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            summary = json.loads(response.read())["summary"]
            self.assertEqual(summary["title"], "中文标题")
            self.assertEqual(summary["title_zh"], "中文标题")
            self.assertEqual(summary["themes"][0]["name"], "主题")
            self.assertEqual(summary["themes"][0]["description_zh"], "描述")
            section = summary["sections"][0]
            self.assertEqual(section["title"], "章节")
            self.assertEqual(section["summary"], "摘要")
            self.assertEqual(section["summary_zh"], "摘要")
            self.assertEqual(section["key_points"][0]["text"], "要点")
            self.assertEqual(section["key_points"][0]["text_zh"], "要点")
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

        data["title"] = "English title"
        summary = serve_summaries.normalized_summary(data, path)
        self.assertEqual(summary["title"], "English title")
        self.assertEqual(summary["title_zh"], "中文标题")

    def test_rejects_invalid_ids_and_missing_summaries(self):
        index = serve_summaries.SummaryIndex(self.videos)
        self.assertIsNone(index.find("not-a-video-id"))
        self.assertIsNone(index.find("abcdefghijk"))

    def test_watch_progress_uses_exact_ten_minute_started_threshold(self):
        video_id = "dQw4w9WgXcQ"
        for _ in range(9):
            progress = self.progress_store.update(video_id, {
                "action": "progress",
                "played_seconds": 60,
                "position_seconds": 540,
                "duration_seconds": 3600,
            })
        progress = self.progress_store.update(video_id, {
            "action": "progress",
            "played_seconds": 59,
            "position_seconds": 599,
            "duration_seconds": 3600,
        })
        self.assertEqual(progress["watched_seconds"], 599)
        self.assertEqual(progress["status"], "not_started")

        progress = self.progress_store.update(video_id, {
            "action": "progress",
            "played_seconds": 1,
            "position_seconds": 600,
            "duration_seconds": 3600,
        })
        self.assertEqual(progress["watched_seconds"], 600)
        self.assertEqual(progress["status"], "in_progress")

    def test_short_video_can_complete_without_becoming_in_progress(self):
        progress = self.progress_store.update("dQw4w9WgXcQ", {
            "action": "progress",
            "played_seconds": 45,
            "position_seconds": 295,
            "duration_seconds": 300,
            "completed": True,
        })
        self.assertEqual(progress["status"], "completed")
        self.assertIsNotNone(progress["completed_at"])

    def test_manual_completion_undo_and_reset(self):
        video_id = "dQw4w9WgXcQ"
        completed = self.progress_store.update(video_id, {"action": "mark_complete"})
        self.assertEqual(completed["status"], "completed")

        incomplete = self.progress_store.update(video_id, {"action": "mark_incomplete"})
        self.assertEqual(incomplete["status"], "not_started")
        self.assertIsNone(incomplete["completed_at"])

        reset = self.progress_store.update(video_id, {"action": "reset"})
        self.assertEqual(reset["watched_seconds"], 0)
        self.assertEqual(reset["last_position_seconds"], 0)
        self.assertEqual(reset["status"], "not_started")

    def test_manual_started_selection_persists_before_ten_minutes(self):
        video_id = "dQw4w9WgXcQ"
        started = self.progress_store.update(video_id, {
            "action": "set_status",
            "status": "in_progress",
        })
        self.assertEqual(started["status"], "in_progress")
        self.assertEqual(started["manual_status"], "in_progress")

        progress = self.progress_store.update(video_id, {
            "action": "progress",
            "played_seconds": 12,
            "position_seconds": 12,
            "duration_seconds": 300,
        })
        self.assertEqual(progress["status"], "in_progress")

        reset = self.progress_store.update(video_id, {
            "action": "set_status",
            "status": "not_started",
        })
        self.assertEqual(reset["status"], "not_started")
        self.assertEqual(reset["watched_seconds"], 0)

    def test_progress_file_is_valid_and_large_deltas_are_capped(self):
        progress = self.progress_store.update("dQw4w9WgXcQ", {
            "action": "progress",
            "played_seconds": 999,
            "position_seconds": 120,
            "duration_seconds": 300,
        })
        self.assertEqual(progress["watched_seconds"], 60)
        saved = json.loads((self.videos / "watch-progress.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["schema_version"], 1)
        self.assertEqual(saved["videos"]["dQw4w9WgXcQ"]["watched_seconds"], 60)

    def test_watch_progress_api_rejects_web_writes_and_accepts_extension_protocol(self):
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            serve_summaries.make_handler(serve_summaries.SummaryIndex(self.videos), self.progress_store),
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        body = json.dumps({"action": "mark_complete"})
        try:
            connection.request("POST", "/api/v1/watch-progress/dQw4w9WgXcQ", body, {
                "Content-Type": "application/json",
                "Origin": "https://example.com",
                "X-YouTube-Summary-Sync": "1",
            })
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
            response.read()

            connection.request("OPTIONS", "/api/v1/watch-progress/dQw4w9WgXcQ", headers={
                "Origin": "chrome-extension://test-extension-id",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type, X-YouTube-Summary-Sync",
            })
            response = connection.getresponse()
            self.assertEqual(response.status, 204)
            self.assertEqual(response.getheader("Access-Control-Allow-Origin"), "chrome-extension://test-extension-id")
            response.read()

            connection.request("POST", "/api/v1/watch-progress/dQw4w9WgXcQ", body, {
                "Content-Type": "application/json",
                "Origin": "chrome-extension://test-extension-id",
                "X-YouTube-Summary-Sync": "1",
            })
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertEqual(payload["progress"]["status"], "completed")

            connection.request("POST", "/api/v1/watch-progress/dQw4w9WgXcQ", json.dumps({
                "action": "set_status",
                "status": "in_progress",
            }), {
                "Content-Type": "application/json",
                "Origin": "null",
                "X-YouTube-Summary-Sync": "1",
            })
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertEqual(payload["progress"]["status"], "in_progress")

            connection.request("GET", "/api/v1/watch-progress")
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertEqual(payload["videos"]["dQw4w9WgXcQ"]["status"], "in_progress")
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
