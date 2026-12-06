import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "process_video.py"
SPEC = importlib.util.spec_from_file_location("process_video", SCRIPT)
process_video = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(process_video)


class SummaryTemplateTests(unittest.TestCase):
    def test_new_summary_template_contains_aligned_bilingual_fields(self):
        template = process_video.create_summary_template(
            {"video_id": "dQw4w9WgXcQ"},
            {"title": "English video title"},
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        )

        self.assertEqual(template["title"], "English video title")
        self.assertIn("title_zh", template)

        theme = template["themes"][0]
        self.assertIn("name", theme)
        self.assertIn("name_zh", theme)
        self.assertIn("description", theme)
        self.assertIn("description_zh", theme)

        section = template["sections"][0]
        self.assertIn("time", section)
        self.assertIn("title", section)
        self.assertIn("title_zh", section)
        self.assertIn("summary", section)
        self.assertIn("summary_zh", section)
        self.assertNotIn("sections_zh", template)

        point = section["key_points"][0]
        self.assertIn("time", point)
        self.assertIn("text", point)
        self.assertIn("text_zh", point)
        self.assertNotIn("time_zh", point)

        self.assertIn(
            "Write both English and Chinese in the same summarization pass",
            template["notes"],
        )
        self.assertIn(
            "Keep existing fields in English and use _zh fields for Chinese",
            template["notes"],
        )


if __name__ == "__main__":
    unittest.main()
