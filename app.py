"""Nature gallery with natural-language search, inline playback and downloads.

Install:
    pip install flask requests yt-dlp

FFmpeg must also be installed and available on PATH for merging video/audio.

Environment variables:
    YT_KEY
    FB_APP_ID
    FB_APP_SECRET
    FB_CONFIG_ID  # optional

Run:
    python app.py

Open:
    http://localhost:5000
"""

import argparse
import os
import secrets
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import requests
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
)
from markupsafe import escape

from search import (
    GRAPH,
    fetch_instagram_raw,
    fetch_youtube_raw,
    filter_and_rank_items,
    get_json,
    interpret_prompt,
)
from storage import DownloadStore, TTLCache


def load_dotenv(path=".env"):
    """Load KEY=VALUE lines from a .env file into os.environ (no dependency)."""
    env_path = Path(path)
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


DATA_DIR = Path(os.environ.get("NG_DATA_DIR", Path(__file__).resolve().parent))
load_dotenv(DATA_DIR / ".env")

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:5000").rstrip("/")
REDIRECT = f"{BASE_URL}/callback"
AUTO_REFRESH_MS = 5 * 60 * 1000

# Raw provider responses are cached by query/hashtag only so filter and sort
# changes never spend another YouTube search quota call.
CACHE = TTLCache(ttl_seconds=15 * 60, max_entries=200)
STORE = DownloadStore(DATA_DIR / "downloads")

# The token remains in server memory. This app is designed for one local user.
ig = {}

PRESETS = [
    ("Calm forest", "I feel stressed and want calm forest videos"),
    ("Waterfalls", "Peaceful waterfall videos under two minutes"),
    ("Wildlife", "Exciting wildlife videos without people"),
    ("Ocean", "Relaxing ocean waves and beach videos"),
    ("Night sky", "Beautiful night sky and stars videos"),
    ("Rain", "Cozy rainy forest videos"),
    ("Mountains", "Inspiring mountain videos"),
    ("Snow", "Peaceful snow and winter videos"),
]

SORTS = ["relevance", "newest", "oldest", "shortest", "longest"]

JOBS = {}
JOB_ORDER = deque()
JOBS_LOCK = threading.Lock()
MAX_JOBS = 50
DOWNLOAD_TIMEOUT = 900


def record_job(job):
    with JOBS_LOCK:
        JOBS[job["id"]] = job
        JOB_ORDER.append(job["id"])
        while len(JOB_ORDER) > MAX_JOBS:
            old_id = JOB_ORDER.popleft()
            JOBS.pop(old_id, None)


def get_job(job_id):
    with JOBS_LOCK:
        return JOBS.get(job_id)


def active_job_for(video_id):
    with JOBS_LOCK:
        for job in JOBS.values():
            if job["video_id"] == video_id and job["state"] == "running":
                return job
    return None


def youtube_video_id(url):
    """Extract and validate a YouTube video ID from a supported URL."""
    try:
        parsed = urlparse(url or "")
    except ValueError:
        return None

    if parsed.scheme not in {"http", "https"}:
        return None

    host = (parsed.hostname or "").lower()
    parts = [part for part in parsed.path.split("/") if part]
    video_id = None

    if host in {"youtu.be", "www.youtu.be"} and parts:
        video_id = parts[0]
    elif host in {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
    }:
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [None])[0]
        elif len(parts) >= 2 and parts[0] in {"shorts", "embed", "live"}:
            video_id = parts[1]

    if not video_id or not STORE.is_valid_id(video_id):
        return None
    return video_id


def raw_youtube(intent):
    api_key = os.environ.get("YT_KEY")
    return CACHE.get_or_load(
        ("youtube_raw", intent["query"], api_key),
        lambda: fetch_youtube_raw(intent["query"], api_key),
    )


def raw_instagram(intent):
    if not ig:
        return []
    subject = intent["subjects"][0] if intent["subjects"] else intent["query"].split()[0]
    return CACHE.get_or_load(
        ("instagram_raw", subject, ig.get("user"), hash(ig.get("token"))),
        lambda: fetch_instagram_raw(subject, ig.get("user"), ig.get("token")),
    )


def run_download(job, video_id):
    output_template = STORE.directory / f"{video_id}.%(ext)s"
    command = [
        "yt-dlp",
        "--no-playlist",
        "--restrict-filenames",
        "--merge-output-format",
        "mp4",
        "--output",
        str(output_template),
        "--no-progress",
        f"https://www.youtube.com/watch?v={video_id}",
    ]

    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=DOWNLOAD_TIMEOUT,
        )
    except FileNotFoundError:
        job.update(state="error", error="yt_dlp_missing")
        return
    except subprocess.TimeoutExpired:
        job.update(state="error", error="timeout")
        return
    except subprocess.CalledProcessError:
        job.update(state="error", error="failed")
        return

    if not STORE.best_file_for(video_id):
        job.update(state="error", error="file_missing")
        return

    job.update(state="done")


@app.route("/login")
def login():
    if not os.environ.get("FB_APP_ID") or not os.environ.get("FB_APP_SECRET"):
        return (
            "Facebook App ID or Secret is missing. Close the app, delete "
            "keys.bat, run start.bat again and enter both."
        ), 400

    session["state"] = secrets.token_urlsafe(16)
    params = {
        "client_id": os.environ["FB_APP_ID"],
        "redirect_uri": REDIRECT,
        "state": session["state"],
    }
    config_id = os.environ.get("FB_CONFIG_ID")
    if config_id:
        # Facebook Login for Business: permissions live in the config.
        params.update(
            config_id=config_id,
            response_type="code",
            override_default_response_type="true",
        )
    else:
        params["scope"] = "instagram_basic,pages_show_list"

    return redirect(
        "https://www.facebook.com/v25.0/dialog/oauth?"
        + urlencode(params)
    )


@app.route("/callback")
def callback():
    state = session.pop("state", None)
    if (
        not state
        or request.args.get("state") != state
        or "code" not in request.args
    ):
        return "Login failed", 400

    try:
        token = get_json(
            f"{GRAPH}/oauth/access_token",
            client_id=os.environ["FB_APP_ID"],
            client_secret=os.environ["FB_APP_SECRET"],
            redirect_uri=REDIRECT,
            code=request.args["code"],
        )["access_token"]

        pages = get_json(
            f"{GRAPH}/me/accounts",
            fields="instagram_business_account",
            access_token=token,
        )["data"]

        for page in pages:
            if "instagram_business_account" in page:
                ig.update(
                    token=token,
                    user=page["instagram_business_account"]["id"],
                )
                CACHE.clear()
                return redirect("/")

        # Show what Meta returned, but never show the token.
        permissions = get_json(
            f"{GRAPH}/me/permissions",
            access_token=token,
        )["data"]
        granted = ", ".join(
            permission["permission"]
            for permission in permissions
            if permission["status"] == "granted"
        )
        names = get_json(
            f"{GRAPH}/me/accounts",
            fields="name",
            access_token=token,
        )["data"]
        page_names = ", ".join(page.get("name", "?") for page in names)

        return (
            "No Instagram professional account found.<br>"
            f"App ID: {escape(os.environ['FB_APP_ID'])}<br>"
            f"Permissions granted: {escape(granted or 'none')}<br>"
            f"Pages returned ({len(names)}): "
            f"{escape(page_names or 'none')}"
        ), 400

    except requests.HTTPError as error:
        # Show Meta's message only because the URL contains the secret.
        try:
            message = error.response.json()["error"]["message"]
        except (ValueError, KeyError):
            message = f"HTTP {error.response.status_code}"
        return f"Meta rejected the login: {escape(message)}", 400

    except (requests.RequestException, KeyError) as error:
        return f"Login failed ({type(error).__name__})", 502


@app.route("/download", methods=["POST"])
def download():
    prompt = request.form.get("q", "")[:300]
    video_id = youtube_video_id(request.form.get("url", ""))

    if not video_id:
        return redirect("/?" + urlencode({
            "q": prompt,
            "download_error": "invalid_url",
        }))

    existing = active_job_for(video_id)
    if existing:
        return redirect("/?" + urlencode({"q": prompt, "job": existing["id"]}))

    job = {
        "id": uuid.uuid4().hex,
        "video_id": video_id,
        "state": "running",
        "error": None,
        "started_at": time.monotonic(),
    }
    record_job(job)
    threading.Thread(
        target=run_download,
        args=(job, video_id),
        daemon=True,
    ).start()

    return redirect("/?" + urlencode({"q": prompt, "job": job["id"]}))


@app.route("/jobs/<job_id>")
def job_status(job_id):
    job = get_job(job_id)
    if not job:
        return jsonify({"state": "unknown"}), 404
    payload = {
        "state": job["state"],
        "video_id": job["video_id"],
        "error": job["error"],
    }
    if job["state"] == "running":
        payload["elapsed"] = int(time.monotonic() - job.get("started_at", time.monotonic()))
    return jsonify(payload)


@app.route("/downloads/<video_id>", methods=["DELETE", "POST"])
def delete_download(video_id):
    if not STORE.is_valid_id(video_id):
        return "Invalid video ID", 400
    removed = STORE.delete(video_id)
    if not removed:
        return "Downloaded video not found", 404
    return jsonify({"deleted": removed})


@app.route("/downloads/<video_id>")
def downloaded_media(video_id):
    if not STORE.is_valid_id(video_id):
        return "Invalid video ID", 400
    best = STORE.best_file_for(video_id)
    if not best:
        return "Downloaded video not found", 404
    return send_from_directory(STORE.directory, best.name)


@app.route("/settings", methods=["GET", "POST"])
def settings():
    message = None
    if request.method == "POST":
        values = {}
        for key in ("YT_KEY", "FB_APP_ID", "FB_APP_SECRET", "FB_CONFIG_ID", "APP_BASE_URL"):
            submitted = request.form.get(key, "").strip()
            # Leaving the secret blank keeps the existing one.
            if key == "FB_APP_SECRET" and not submitted:
                submitted = os.environ.get(key, "")
            values[key] = submitted
        lines = [f"{key}={value}" for key, value in values.items() if value]
        (DATA_DIR / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8")
        # Update the running process immediately without needing a restart.
        for key, value in values.items():
            if value:
                os.environ[key] = value
            else:
                os.environ.pop(key, None)
        CACHE.clear()
        message = "Settings saved."

    static_dir = Path(app.root_path) / "static"
    if not static_dir.is_dir():
        static_dir = Path(sys._MEIPASS) / "static"
    asset_version = int(max(
        (static_dir / "style.css").stat().st_mtime,
        (static_dir / "app.js").stat().st_mtime,
    ))

    return render_template(
        "settings.html",
        yt_key=bool(os.environ.get("YT_KEY")),
        fb_app_id=os.environ.get("FB_APP_ID", ""),
        fb_secret_set=bool(os.environ.get("FB_APP_SECRET")),
        fb_config_id=os.environ.get("FB_CONFIG_ID", ""),
        app_base_url=os.environ.get("APP_BASE_URL", ""),
        env_path=str(DATA_DIR / ".env"),
        message=message,
        asset_version=asset_version,
    )


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


@app.route("/cache/clear", methods=["POST"])
def clear_cache():
    CACHE.clear()
    return redirect("/?" + urlencode({"q": request.form.get("q", "")}))


@app.route("/")
def home():
    if not os.environ.get("YT_KEY") and not request.args.get("q"):
        return redirect("/settings")

    prompt = request.args.get("q", "calm forest videos")
    sort = request.args.get("sort", "relevance")
    if sort not in SORTS:
        sort = "relevance"
    errors = []
    items = []
    intent = None

    try:
        intent = interpret_prompt(prompt)
    except ValueError as error:
        errors.append(str(error))
        prompt = "calm forest videos"
        intent = interpret_prompt(prompt)

    sources = []
    if intent["source"] in {"both", "youtube"}:
        sources.append(("YouTube", raw_youtube))
    if intent["source"] in {"both", "instagram"}:
        sources.append(("Instagram", raw_instagram))

    raw_items = []
    for name, source in sources:
        try:
            raw_items.extend(source(intent))
        except (requests.RequestException, KeyError) as error:
            # Do not print the exception because its URL can contain secrets.
            errors.append(f"{name} failed ({type(error).__name__})")

    items = filter_and_rank_items(raw_items, intent, sort=sort)

    downloads = []
    for path in STORE.recent():
        stat = path.stat()
        downloads.append({
            "id": path.stem,
            "name": path.name,
            "size_mb": round(stat.st_size / (1024 * 1024), 1),
            "date": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d"),
        })

    static_dir = Path(app.root_path) / "static"
    if not static_dir.is_dir():
        static_dir = Path(sys._MEIPASS) / "static"
    asset_version = int(max(
        (static_dir / "style.css").stat().st_mtime,
        (static_dir / "app.js").stat().st_mtime,
    ))

    return render_template(
        "index.html",
        presets=PRESETS,
        sorts=SORTS,
        sort=sort,
        prompt=prompt,
        intent=intent,
        items=items,
        errors=errors,
        downloads=downloads,
        logged_in=bool(ig),
        downloaded=request.args.get("downloaded"),
        download_error=request.args.get("download_error"),
        job=get_job(request.args.get("job")) if request.args.get("job") else None,
        auto_refresh_ms=AUTO_REFRESH_MS,
        asset_version=asset_version,
    )


def main():
    parser = argparse.ArgumentParser(description="Nature Gallery")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--host", default="localhost")
    args = parser.parse_args()
    if "APP_BASE_URL" not in os.environ:
        REDIRECT = f"http://localhost:{args.port}/callback"
    app.run(host=args.host, port=args.port, threaded=True)


if __name__ == "__main__":
    main()
