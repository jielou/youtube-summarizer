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

No transcript or summary is sent to a remote service. The extension asks a
small read-only server on this Mac for a single matching summary.

## Install locally

1. Start the local Bridge from the project root. Keep this terminal open while
   using the extension:

   ```bash
   python3 youtube-summarizer/scripts/serve_summaries.py --videos-dir ./videos
   ```

   The Bridge binds only to `127.0.0.1:8765` by default. It scans your existing
   `videos/**/summary.json` files on every request, so completed or edited
   summaries appear after pressing the panel's refresh button.

2. Open `chrome://extensions`, enable **Developer mode**, choose **Load
   unpacked**, then select this `youtube-summarizer/extension/` directory.

3. Open a desktop YouTube watch page for a video that already has a completed
   summary. The **YouTube Summary · synced** card appears above the suggested
   videos on the right.

If you start the Bridge on another local port, open the extension's **Details →
Extension options** and enter its localhost URL. For privacy, the setting only
accepts `localhost` or `127.0.0.1` addresses.

## Daily workflow

Continue using the normal workflow unchanged:

```bash
python3 youtube-summarizer/scripts/process_video.py "YOUTUBE_URL"
# Complete and validate summary.json, then:
python3 youtube-summarizer/scripts/generate_html.py \
  --input videos/YYYY/MM/<slug>/summary.json \
  --output videos/YYYY/MM/<slug>/summary.html
```

The generated `summary.html` and `videos/index.html` remain useful offline and
are not read or modified by the extension. The extension reads the same
`summary.json` source of truth while YouTube is open.

## Troubleshooting

- **“Bridge is not running”**: run the command in step 1, then press ↻ in the
  panel.
- **“No local summary”**: make sure the video ID in `summary.json` matches the
  YouTube URL, and that the JSON contains timestamped `sections`.
- **The card does not appear**: reload the YouTube tab after loading or
  updating the unpacked extension. The layout is optimized for desktop YouTube
  watch pages, where it is placed alongside the player.
