import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "process_video.py"
SPEC = importlib.util.spec_from_file_location("process_video", SCRIPT)
process_video = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(process_video)


class WatchProgressDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.videos = Path(self.temp_dir.name) / "videos"
        self.video_dir = self.videos / "2026" / "08" / "example"
        self.video_dir.mkdir(parents=True)
        (self.video_dir / "summary.html").write_text("<!doctype html>", encoding="utf-8")
        (self.video_dir / "summary.json").write_text(json.dumps({
            "title": "A dashboard progress test",
            "video_id": "dQw4w9WgXcQ",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "duration": "01:00:00",
            "summary_date": "2026-08-22",
            "tags": ["Test"],
            "themes": [{"name": "Theme", "description": "Dashboard test"}],
            "sections": [],
        }), encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_embeds_saved_progress_and_live_sync_controls(self):
        (self.videos / "watch-progress.json").write_text(json.dumps({
            "schema_version": 1,
            "videos": {
                "dQw4w9WgXcQ": {
                    "status": "in_progress",
                    "watched_seconds": 700,
                    "last_position_seconds": 900,
                }
            },
        }), encoding="utf-8")

        html = process_video.generate_index_html(self.videos)

        self.assertIn('data-watch-status="in_progress"', html)
        self.assertIn('11:40 watched · resume at 15:00', html)
        self.assertIn('data-watch-filter="completed"', html)
        self.assertIn("/api/v1/watch-progress", html)
        self.assertIn("setInterval(refreshWatchProgress, 5000)", html)
        self.assertIn("Continue · 15:00", html)

    def test_malformed_saved_numbers_do_not_remove_video_from_dashboard(self):
        (self.videos / "watch-progress.json").write_text(json.dumps({
            "schema_version": 1,
            "videos": {
                "dQw4w9WgXcQ": {
                    "status": "unexpected",
                    "watched_seconds": "not-a-number",
                    "last_position_seconds": None,
                }
            },
        }), encoding="utf-8")

        html = process_video.generate_index_html(self.videos)

        self.assertIn("A dashboard progress test", html)
        self.assertIn('data-watch-status="not_started"', html)
        self.assertIn("Play 10 minutes to mark as started", html)


if __name__ == "__main__":
    unittest.main()
