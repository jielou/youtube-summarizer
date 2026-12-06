import importlib.util
import re
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "generate_html.py"
SPEC = importlib.util.spec_from_file_location("generate_html", SCRIPT)
generate_html_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(generate_html_module)


def bilingual_summary():
    return {
        "title": "English video title",
        "title_zh": "中文视频标题",
        "video_id": "dQw4w9WgXcQ",
        "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "duration": "00:10:00",
        "summary_date": "2026-10-21",
        "tags": ["AI"],
        "themes": [{
            "name": "English theme",
            "name_zh": "中文主题",
            "description": "English theme description",
            "description_zh": "中文主题描述",
        }],
        "sections": [{
            "time": "00:00:00",
            "title": "English section title",
            "title_zh": "中文章节标题",
            "summary": "English section summary",
            "summary_zh": "中文章节摘要",
            "key_points": [{
                "time": "00:01:00",
                "text": "English key point",
                "text_zh": "中文要点",
            }],
        }],
    }


def language_controls(html):
    match = re.search(
        r'<div class="language-controls".*?</div>',
        html,
        flags=re.DOTALL,
    )
    assert match is not None
    return match.group(0)


def language_button(html, mode):
    match = re.search(
        rf'<button[^>]+data-language-option="{mode}"[^>]*>',
        language_controls(html),
    )
    assert match is not None
    return match.group(0)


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

    def test_bilingual_page_defaults_to_english_and_exposes_all_modes(self):
        html = generate_html_module.generate_html(bilingual_summary())

        self.assertIn('<html lang="en">', html)
        self.assertIn('data-summary-language="en"', html)
        self.assertIn('aria-label="Summary language"', html)
        self.assertIn('aria-pressed="true"', language_button(html, "en"))
        self.assertIn('aria-pressed="false"', language_button(html, "zh"))
        self.assertIn('aria-pressed="false"', language_button(html, "both"))
        self.assertNotIn("disabled", language_button(html, "en"))
        self.assertNotIn("disabled", language_button(html, "zh"))
        self.assertNotIn("disabled", language_button(html, "both"))
        self.assertIn("function setSummaryLanguage(mode)", html)
        self.assertIn('body[data-summary-language="both"] .summary-lang', html)

    def test_bilingual_content_covers_title_themes_toc_sections_and_key_points(self):
        html = generate_html_module.generate_html(bilingual_summary())

        self.assertIn('data-summary-lang="en" lang="en">English video title</span>', html)
        self.assertIn('data-summary-lang="zh" lang="zh-CN">中文视频标题</span>', html)
        self.assertIn('data-summary-lang="en" lang="en">English theme</span>', html)
        self.assertIn('data-summary-lang="zh" lang="zh-CN">中文主题</span>', html)
        self.assertIn('data-summary-lang="en" lang="en">English section title</span>', html)
        self.assertIn('data-summary-lang="zh" lang="zh-CN">中文章节标题</span>', html)
        self.assertIn('data-summary-lang="en" lang="en">English section summary</span>', html)
        self.assertIn('data-summary-lang="zh" lang="zh-CN">中文章节摘要</span>', html)

        point_start = html.index('<span class="key-point-text">')
        point_end = html.index('</li>', point_start)
        point_html = html[point_start:point_end]
        self.assertLess(point_html.index("English key point"), point_html.index("中文要点"))
        self.assertEqual(point_html.count('data-summary-lang='), 2)

    def test_missing_english_disables_english_and_bilingual_modes(self):
        data = bilingual_summary()
        data["themes"] = [{
            "name_zh": "只有中文主题",
            "description_zh": "只有中文描述",
        }]
        data["sections"] = [{
            "time": "00:00:00",
            "title_zh": "只有中文章节",
            "summary_zh": "只有中文摘要",
            "key_points": [{"time": "00:01:00", "text_zh": "只有中文要点"}],
        }]

        html = generate_html_module.generate_html(data)

        self.assertIn('<html lang="zh-CN">', html)
        self.assertIn('data-summary-language="zh"', html)
        self.assertIn("disabled", language_button(html, "en"))
        self.assertNotIn("disabled", language_button(html, "zh"))
        self.assertIn("disabled", language_button(html, "both"))
        self.assertIn('aria-disabled="true"', language_button(html, "en"))
        self.assertIn('if (!button || button.disabled) return;', html)

    def test_legacy_english_summary_disables_chinese_and_bilingual_modes(self):
        data = bilingual_summary()
        for theme in data["themes"]:
            theme.pop("name_zh")
            theme.pop("description_zh")
        for section in data["sections"]:
            section.pop("title_zh")
            section.pop("summary_zh")
            for point in section["key_points"]:
                point.pop("text_zh")
        data.pop("title_zh")

        html = generate_html_module.generate_html(data)

        self.assertIn('data-summary-language="en"', html)
        self.assertNotIn("disabled", language_button(html, "en"))
        self.assertIn("disabled", language_button(html, "zh"))
        self.assertIn("disabled", language_button(html, "both"))
        self.assertIn('data-summary-lang="en" lang="en">English key point</span>', html)

    def test_copy_summary_uses_the_current_language_mode(self):
        html = generate_html_module.generate_html(bilingual_summary())

        self.assertIn("function visibleSummaryText", html)
        self.assertIn("variant.dataset.summaryLang === mode", html)
        self.assertIn("mode === 'both'", html)
        self.assertIn("visibleSummaryText(header)", html)
        self.assertIn("visibleSummaryText(txt)", html)
        self.assertNotIn("header.textContent", html)
        self.assertNotIn("txt.textContent", html)


if __name__ == "__main__":
    unittest.main()
