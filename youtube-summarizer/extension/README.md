# YouTube Summary Sync extension

This unpacked Chrome extension puts a compact, time-synced view of a local
`summary.json` directly in the right-hand column of a YouTube watch page.
It is a companion to the existing static HTML output, not a replacement for it.

## What it does

- Matches the currently open YouTube video by its video ID.
- Shows sections and key points from the existing `summary.json`.
- Follows the native YouTube player's current time and highlights the matching
  section and key point.
- Seeks the YouTube player when a section or key point is clicked.
- Notices YouTube's in-page navigation, including the next video in a playlist.
- Keeps the title and current **Watching** context visible while the timeline
  scrolls independently; use `A−` / `A+` in the header to set a comfortable
  reading size (the choice is remembered locally).
- Tracks effective playback time without counting timeline jumps as watched
  time. At 10 minutes the status changes from **Not started** to **In progress**.
- Marks natural playback near the end as **Watched**. Short videos can move
  directly from Not started to Watched.
- Provides direct **Not started**, **Started**, and **Watched** choices, shared
  with the local summary page.
- Detects YouTube advertisements, pauses timeline sync and watch tracking while
  they play, then resumes from a fresh main-video baseline.

No transcript or summary is sent to a remote service. The extension asks a
small loopback-only server on this Mac for a matching summary and stores watch
activity in `videos/watch-progress.json`. Summary files are never modified.

## Install locally

1. Start the local Bridge from the project root. Keep this terminal open while
   using the extension:

   ```bash
   python3 youtube-summarizer/scripts/serve_summaries.py --videos-dir ./videos
   ```

   The Bridge binds only to `127.0.0.1:8765` by default. It scans your existing
   `videos/**/summary.json` files on every request, so completed or edited
   summaries appear after pressing the panel's refresh button. Watch progress
   is written atomically to `videos/watch-progress.json`.

2. Open `chrome://extensions`, enable **Developer mode**, choose **Load
   unpacked**, then select this `youtube-summarizer/extension/` directory.

3. Open a desktop YouTube watch page for a video that already has a completed
   summary. The **YouTube Summary · synced** card appears above the suggested
   videos on the right.

If you start the Bridge on another local port, open the extension's **Details →
Extension options** and enter its localhost URL. For privacy, the setting only
accepts `localhost` or `127.0.0.1` addresses.

## Daily workflow

Continue using the normal workflow. New summaries contain English in the
established fields and Chinese in matching `_zh` fields. The Bridge preserves
both and falls back to Chinese when an English field is blank, including for
Chinese-only summaries:

```bash
python3 youtube-summarizer/scripts/process_video.py "YOUTUBE_URL"
# Complete and validate the bilingual summary.json, then:
python3 youtube-summarizer/scripts/generate_html.py \
  --input videos/YYYY/MM/<slug>/summary.json \
  --output videos/YYYY/MM/<slug>/summary.html
```

The generated `summary.html` and `videos/index.html` remain useful offline and
are not modified by the extension. The dashboard displays the saved watch-state
snapshot embedded during generation; while the Bridge runs, it refreshes the
status badges and resume links every five seconds.

The dashboard uses port `8765` by default. If the Bridge uses another local
port, append a localhost-only `bridge` query parameter when opening the index,
for example:

```text
videos/index.html?bridge=http://127.0.0.1:8875
```

## Watch-status rules

- **Not started:** less than 10 minutes of effective playback.
- **In progress:** at least 10 minutes, unless already completed.
- **Watched:** marked manually, or reached the final 5% / final two minutes
  during normal playback. The smaller ending window is used.
- A recent seek into the ending window does not immediately mark completion.
- Selecting **Not started** clears accumulated time and the resume position
  after confirmation. Selecting **Started** is a manual override, useful when
  you intentionally want to track a shorter viewing session.

## Troubleshooting

- **“Bridge is not running”**: run the command in step 1, then press ↻ in the
  panel.
- **“No local summary”**: make sure the video ID in `summary.json` matches the
  YouTube URL, and that the JSON contains timestamped `sections`.
- **Watch status does not update**: restart the Bridge after updating this
  project, then reload the unpacked extension from `chrome://extensions`.
- **Summary pauses during an ad**: expected behavior. Advertisement seconds do
  not affect the current section, resume position, or Watched status.
- **Dashboard says live sync is offline**: start the Bridge on port 8765, or
  pass its custom localhost port with the `bridge` query parameter above.
- **The card does not appear**: reload the YouTube tab after loading or
  updating the unpacked extension. The layout is optimized for desktop YouTube
  watch pages, where it is placed alongside the player.
