# Nature Gallery

Local gallery with natural-language search, inline playback, downloads, and
transparent origin signals.

## Setup

```bat
pip install -r requirements.txt
```

FFmpeg must be installed and on `PATH` for merging video and audio during
downloads.

Copy `.env.example` to `.env` (ignored by git) and fill in your credentials:

```ini
YT_KEY=your_youtube_api_key
FB_APP_ID=your_facebook_app_id
FB_APP_SECRET=your_facebook_app_secret
```

`FB_CONFIG_ID` is optional (Facebook Login for Business). `APP_BASE_URL` is
optional (default `http://localhost:5000`) and controls the OAuth callback URL.
Instagram login is optional; YouTube search works with `YT_KEY` alone.

Legacy `keys.bat` (Windows `set "KEY=value"` lines) is still supported and is
also ignored by git. Environment variables set in the shell take precedence
over `.env`.

## Run

Windows:

```bat
start.bat
```

macOS / Linux:

```bash
./start.sh
```

Or directly (with environment variables set):

```bash
python app.py --port 5000
```

Open http://localhost:5000. For Instagram login, register `APP_BASE_URL/callback`
in your Meta app's OAuth redirect URIs (default `http://localhost:5000/callback`).

## Features

- **Natural-language search**: moods, subjects, duration limits ("under two
  minutes", "shorter than 2m"), exclusions ("without people"), source choice,
  and free-form queries (e.g. "murugan divine") without forced nature terms.
- **Deduplication & per-channel cap**: repeated titles from the same channel
  are collapsed so results are more varied.
- **Sorting**: relevance, newest, oldest, shortest, longest.
- **Layout**: 2 / 3 / 4 / Auto columns, light/dark theme, 12-results-at-a-time
  "Show more" (YouTube iframes load lazily on click).
- **Origin info**: "Likely AI" badge when title/caption/description/channel
  mentions AI-generation tools, plus All / Likely AI / No AI keywords /
  Confirmed AI / Confirmed original filters. Your own verdicts are stored in
  `localStorage`.
- **Downloads**: background `yt-dlp` jobs with status polling, duplicate-job
  protection, and delete buttons for local videos.
- **Cache**: raw provider responses cached 15 minutes by query only, so
  changing filters or sorting does not spend another YouTube search quota call.
  "Refresh now" clears the cache.

## Important limitation on AI detection

YouTube and Instagram **do not expose an official AI-generated flag**. The
"Likely AI" badge is only a keyword heuristic over available metadata:
a match means *likely AI*, and no badge means *no AI keywords found* — **not**
"original". Use the Mark origin buttons to record your own verdicts locally.

## Tests

```bat
python -m pytest -q
```
