import importlib.util
import json
import tempfile
import unittest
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

    def test_rejects_invalid_ids_and_missing_summaries(self):
        index = serve_summaries.SummaryIndex(self.videos)
        self.assertIsNone(index.find("not-a-video-id"))
        self.assertIsNone(index.find("abcdefghijk"))


if __name__ == "__main__":
    unittest.main()
