# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.0.0] - 2026-10-24

### Added

- Automatic English and Simplified Chinese summary content for new videos,
  written in the same agent pass without a separate translation request.
- Additive bilingual `summary.json` fields: `title_zh`, `name_zh`,
  `description_zh`, `summary_zh`, and `text_zh`, while one shared timestamp
  structure keeps both languages aligned.
- Summary-page language controls for **English** (default), **中文**, and
  **English + 中文**. Inline bilingual mode places English directly before
  Chinese inside each text block and key point.
- Native disabled states for unavailable languages: without English, both
  English and bilingual controls are dimmed and cannot be pressed; the same
  rule applies when Chinese is absent.
- Tests covering bilingual rendering, English-then-Chinese key-point order,
  language fallback, disabled controls, legacy English summaries, and the new
  bilingual summary template.

### Changed

- The Copy Summary action now exports the currently selected language mode.
- `process_video.py` creates a bilingual template with explicit agent guidance.
- `SKILL.md` and `reference.md` document the required English/Chinese fields,
  shared timestamps, and bilingual HTML behavior.

### Compatibility

- Existing generated `videos/` files are unchanged. Legacy summaries continue
  to use the original fields as English and can add optional `_zh` fields when
  regenerated.
- The local Bridge and Chrome extension continue to read the established
  English fields; watch status, timestamps, search, filters, and offline HTML
  behavior are preserved.

## [0.6.1] - 2026-08-23

### Fixed

- Pause summary timeline syncing and watch-progress tracking while YouTube is
  playing an advertisement.
- Ignore advertisement seek, pause, and ended events so ads cannot inflate
  watched time or incorrectly mark a video as Watched.
- Reset the playback baseline after an ad so returning to the main video does
  not produce a false timestamp jump.

## [0.6.0] - 2026-08-22

### Added

- Three-state watch tracking for summarized videos: **Not started**, **In
  progress**, and **Watched**. Effective playback reaches In progress after 10
  minutes; natural playback near the end or a manual action marks completion.
- Matching manual Not started, Started, and Watched controls in the YouTube
  side panel and every generated local summary page.
- Persistent local `videos/watch-progress.json` storage with atomic writes,
  validated updates, and loopback-only Bridge APIs.
- Dashboard watch-status badges, combined status/topic/search filters, live
  Bridge refresh, saved offline snapshots, and resume-at-position Watch links.
- Tests for threshold transitions, short-video completion, manual state changes,
  API write restrictions, malformed snapshots, and dashboard generation.

### Security

- Summary files remain read-only. Watch-state writes accept only the fixed
  progress schema and reject remote browser origins; the local dashboard and
  Chrome extension are permitted to update their shared status.

### Compatibility

- Existing `summary.json` and `summary.html` behavior is unchanged. The static
  dashboard remains usable without the Bridge and shows its latest generated
  watch-state snapshot.

## [0.5.0] - 2026-08-17

### Added

- Optional `youtube-summarizer/extension/` Manifest V3 Chrome extension for
  reading a timestamped summary beside a desktop YouTube video.
- Section and key-point synchronization with YouTube's native player; clicking
  either timestamp seeks the video, and YouTube SPA navigation reloads the
  matching summary.
- `serve_summaries.py`, a local read-only Bridge that binds to loopback and
  indexes the existing `videos/**/summary.json` files by video ID.
- Extension setup, privacy, and troubleshooting documentation.
- oEmbed metadata fallback when `yt-dlp` cannot retrieve a YouTube title,
  preventing opaque `video_<id>` folders by default while retaining an explicit
  `--allow-no-title` escape hatch.

### Compatibility

- The established `process_video.py` → `summary.json` → `generate_html.py`
  workflow is unchanged. Static `summary.html` and `videos/index.html` remain
  independent, offline artifacts.

## [0.4.0] - 2026-08-03

### Changed

**Breaking: videos are now organized by year/month**
- Video directories moved from `videos/<slug>/` to `videos/YYYY/MM/<slug>/`, based on the `summary_date` field in `summary.json`
- `process_video.py`: new videos are created under `videos/YYYY/MM/` using the current date; index generation now scans recursively (`rglob`) so nested video directories are discovered, and card links are relative to the `videos/` root (e.g. `2026/08/<slug>/summary.html`)
- `generate_html.py`: locates the `videos/` root by walking up from the output path instead of assuming a fixed depth; the "Back to all videos" link is now `../../../index.html` to match the deeper layout
- `SKILL.md`, `reference.md`, `README.md`: all example paths and directory trees updated to the `videos/YYYY/MM/<slug>/` layout
- `youtube-summarizer.skill`: repackaged with the updated scripts and docs

## [0.3.0] - 2026-04-24

### Added

**Index page — full redesign**
- SaaS-style grid gallery with indigo accent and lavender/blue radial gradient header
- YouTube thumbnail cards with hover zoom and duration badge overlay
- Real-time search bar — filters cards by title or tag as you type
- Tag filter chips with "More ▼" overflow toggle for large tag collections
- Sort dropdown — by date (newest/oldest) or title (A-Z/Z-A)
- Quick preview modal — click any card to see themes and metadata before opening the full summary
- Card metadata row: 📋 key point count · ⏱ timestamp count · 📖 formatted duration
- Card preview text pulled from the first theme description
- Action buttons in modal: "Read Summary" (filled), "▶ Watch" and "↗ Share" (outlined)

**Summary page — full redesign**
- CSS custom properties for consistent theming throughout
- Light lavender/blue radial gradient header replacing the old solid dark-purple bar
- Logo badge in header with soft box shadow
- Stronger title hierarchy and improved metadata row layout
- Sidebar TOC: active item gets purple-blue background highlight + indigo timestamp pill
- Collapsible section cards with soft shadows and hover tint
- Themes card at top with indigo left accent bars and subtle dividers
- Floating "Copy" button — copies the full summary as markdown
- "🎥 Watch on YouTube" (filled indigo) and "↗ Share" (outlined) buttons in header
- Fully responsive — sidebar collapses gracefully on mobile

**Workflow & tooling**
- `verify_summary.py` — validates `summary.json` before generating HTML: catches large timestamp gaps (>15 min flagged, >20 min error), sections not spanning the full video, key points outside their section window, and out-of-order timestamps
- `reference.md` — internal reference for summary schema, field conventions, and extended tips
- `artifacts/` folder as the canonical home for shared assets (logo, etc.)
- Logo auto-copied from `artifacts/logo.png` into `videos/` on every index update — no more manual placement needed

### Changed
- `generate_html.py`: rebuilt from scratch with the new summary page design
- `process_video.py`: index rebuilt with richer cards, tag/search/sort/modal logic; added logo auto-copy via `shutil`
- `SKILL.md`: condensed and updated to reflect the new UI, features, and verify workflow
- `example_output/`: updated to use a new example video ("Building Claude Code with Boris Cherny") with the new HTML design


## [0.2.0] - 2026-04-18

### Added
- `CHANGELOG.md` to track project changes

### Changed
- `youtube-summarizer/SKILL.md`: Added detailed guidance for handling long videos (>1 hour), including timestamp verification techniques and common mistakes to avoid
- `.gitignore`: Added `videos/` directory to ignore generated video summary folders

## [0.1.0] - 2025-04-11

### Added
- Initial release of YouTube Video Summarizer
- `process_video.py` — Main script to process YouTube videos: fetches metadata, transcripts, creates summary templates, and updates the video index
- `fetch_transcript.py` — Fetches YouTube transcripts and saves them as Markdown
- `generate_html.py` — Generates interactive HTML summaries from `summary.json` with sidebar navigation, collapsible sections, themes, and copy-to-clipboard
- `init_project.py` — Project initialization helper
- Hierarchical summary structure: Sections → Key Points with cross-cutting Themes
- Auto-generated `videos/index.html` listing all summarized videos
- Support for multiple YouTube URL formats (watch, youtu.be, embed, shorts)
