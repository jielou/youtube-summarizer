import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "generate_html.py"
SPEC = importlib.util.spec_from_file_location("generate_html", SCRIPT)
generate_html_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(generate_html_module)


class SummaryDetailPageTests(unittest.TestCase):
    def test_detail_page_uses_videos_root_logo_and_watch_status_controls(self):
        html = generate_html_module.generate_html({
            "title": "A detail page test",
            "video_id": "dQw4w9WgXcQ",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "duration": "00:10:00",
            "sections": [],
            "themes": [],
            "tags": [],
        })

        self.assertIn('<img src="../../../logo.png"', html)
        self.assertIn('data-video-id="dQw4w9WgXcQ"', html)
        self.assertIn('data-watch-status-choice="not_started"', html)
        self.assertIn('data-watch-status-choice="in_progress"', html)
        self.assertIn('data-watch-status-choice="completed"', html)
        self.assertIn('action: \'set_status\'', html)

    def test_detail_page_hides_watch_status_without_a_video_id(self):
        html = generate_html_module.generate_html({
            "title": "No video id",
            "sections": [],
            "themes": [],
            "tags": [],
        })

        self.assertNotIn('data-watch-status-choice=', html)


if __name__ == "__main__":
    unittest.main()
