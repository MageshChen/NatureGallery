"""Tests for intent parsing, filtering, cache, download helpers and routes."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as gallery
from search import (
    ai_signal,
    duration_seconds,
    filter_and_rank_items,
    format_date,
    freeform_query,
    instagram_hashtag,
    interpret_prompt,
    parse_duration,
)
from storage import DownloadStore, TTLCache


def test_interpret_prompt_default():
    intent = interpret_prompt("")
    assert intent["moods"] == ["calm"]
    assert intent["subjects"] == ["forest"]
    assert intent["query"] == "calm forest"


def test_interpret_prompt_full():
    intent = interpret_prompt(
        "I feel stressed and want peaceful waterfall videos under two minutes "
        "without people, only youtube"
    )
    assert intent["moods"] == ["calm"]
    assert intent["subjects"] == ["waterfall"]
    assert intent["excluded"] == ["people"]
    assert intent["max_seconds"] == 120
    assert intent["source"] == "youtube"


def test_interpret_prompt_freeform():
    intent = interpret_prompt("murugan divine")
    assert intent["moods"] == []
    assert intent["subjects"] == []
    assert intent["query"] == "murugan divine"


def test_interpret_prompt_freeform_strips_controls():
    intent = interpret_prompt(
        "murugan divine temple videos under two minutes without people only youtube"
    )
    assert intent["source"] == "youtube"
    assert intent["excluded"] == ["people"]
    assert intent["max_seconds"] == 120
    assert "murugan" in intent["query"]
    assert "youtube" not in intent["query"]
    assert "minutes" not in intent["query"]


def test_freeform_query_keeps_topic_words():
    assert freeform_query("murugan divine status") == "murugan divine status"


def test_interpret_prompt_too_long():
    with pytest.raises(ValueError):
        interpret_prompt("x" * 301)


@pytest.mark.parametrize("phrase,expected", [
    ("videos shorter than 2 minutes", 120),
    ("at most 90 seconds", 90),
    ("a 3 min or less video", 180),
    ("under 2m", 120),
    ("short clips", 180),
    ("longer than 4 minutes", 240),
])
def test_parse_duration(phrase, expected):
    max_seconds, min_seconds = parse_duration(phrase)
    assert (max_seconds or min_seconds) == expected


@pytest.mark.parametrize("value,expected", [
    ("PT1H2M3S", 3723),
    ("P1DT2S", 86402),
    ("PT45S", 45),
    ("P0D", 0),
    ("", 0),
    ("invalid", 0),
])
def test_duration_seconds(value, expected):
    assert duration_seconds(value) == expected


def test_format_date():
    assert format_date("2026-12-30T10:00:00Z") == "2026-12-30"
    assert format_date("not-a-date") == ""
    assert format_date(None) == ""


@pytest.mark.parametrize("text,expected", [
    ("Relaxing forest made with AI #aigenerated", "made with ai"),
    ("A real waterfall in Kerala", None),
    ("Sora text-to-video ocean waves", "sora"),
    ("#Midjourney divine Murugan", "midjourney"),
    ("AI-generated ocean waves", "ai-generated"),
    ("Voice clone devotional", "voice clone"),
])
def test_ai_signal(text, expected):
    assert ai_signal(text) == expected


@pytest.mark.parametrize("subject,expected", [
    ("night sky", "nightsky"),
    ("deepwater", "underwater"),
    ("coral reef", "coralreef"),
    ("waterfall", "waterfall"),
])
def test_instagram_hashtag(subject, expected):
    assert instagram_hashtag(subject) == expected


def make_item(video_id, title, channel="Channel A", duration=60,
              published="2026-01-01", source="YouTube", **extra):
    return {
        "source": source,
        "kind": "VIDEO",
        "video_id": video_id,
        "title": title,
        "duration": duration,
        "src": None,
        "poster": None,
        "link": f"https://youtu.be/{video_id}",
        "embed": f"https://www.youtube-nocookie.com/embed/{video_id}",
        "channel": channel,
        "published": published,
        "ai_signal": None,
        **extra,
    }


def test_filter_dedupes_and_caps_per_channel():
    items = [
        make_item("a" * 11, "Forest Walk", "Chan A", 60),
        make_item("b" * 11, "Forest Walk!", "Chan A", 60),  # duplicate title
        make_item("c" * 11, "Forest Run", "Chan A", 70),
        make_item("d" * 11, "Forest Swim", "Chan A", 80),   # 3rd from Chan A
        make_item("g" * 11, "Forest Hike", "Chan A", 85),   # 4th from Chan A -> capped
        make_item("e" * 11, "Forest Flight", "Chan B", 90),
        make_item("f" * 11, "People in Forest", "Chan C", 50),
    ]
    intent = interpret_prompt("forest without people")
    result = filter_and_rank_items(items, intent)
    ids = [item["video_id"] for item in result]
    assert ids == ["a" * 11, "c" * 11, "d" * 11, "e" * 11]


@pytest.mark.parametrize("sort,expected_ids", [
    ("newest", ["e" * 11, "a" * 11]),
    ("oldest", ["a" * 11, "e" * 11]),
    ("shortest", ["a" * 11, "e" * 11]),
    ("longest", ["e" * 11, "a" * 11]),
])
def test_filter_sorting(sort, expected_ids):
    items = [
        make_item("a" * 11, "First", "A", 30, "2025-01-01"),
        make_item("e" * 11, "Second", "B", 120, "2026-01-01"),
    ]
    result = filter_and_rank_items(items, interpret_prompt("nature"), sort=sort)
    assert [item["video_id"] for item in result] == expected_ids


def test_ttl_cache_expiry_and_bounds(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("storage.time.monotonic", lambda: clock[0])
    cache = TTLCache(ttl_seconds=10, max_entries=2)

    calls = []
    def loader():
        calls.append(1)
        return len(calls)

    assert cache.get_or_load("a", loader) == 1
    assert cache.get_or_load("a", loader) == 1
    assert len(calls) == 1

    clock[0] += 11
    assert cache.get_or_load("a", loader) == 2
    assert len(calls) == 2

    cache.set("b", 1)
    cache.set("c", 2)
    assert cache.get("a") is None
    cache.clear()
    assert cache.get("b") is None


def test_load_dotenv(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nYT_KEY=test_key\nFB_APP_ID='app123'\n", encoding="utf-8")
    for key in ("YT_KEY", "FB_APP_ID"):
        monkeypatch.delenv(key, raising=False)
    gallery.load_dotenv(env_file)
    assert os.environ["YT_KEY"] == "test_key"
    assert os.environ["FB_APP_ID"] == "app123"


@pytest.mark.parametrize("url,expected", [
    ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://m.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://evil.example/watch?v=dQw4w9WgXcQ", None),
    ("javascript:alert(1)", None),
    ("https://youtu.be/short", None),
])
def test_youtube_video_id(url, expected):
    assert gallery.youtube_video_id(url) == expected


def test_download_store(tmp_path):
    store = DownloadStore(tmp_path)
    video = tmp_path / "dQw4w9WgXcQ.mp4"
    video.write_bytes(b"data")
    other = tmp_path / "notes.txt"
    other.write_bytes(b"ignore")

    assert [p.name for p in store.recent()] == [video.name]
    assert store.best_file_for("dQw4w9WgXcQ") == video
    assert store.delete("dQw4w9WgXcQ") == 1
    assert not video.exists()
    assert other.exists()


def test_home_and_cache_clear(monkeypatch):
    monkeypatch.setattr(gallery, "raw_youtube", lambda intent: [])
    monkeypatch.setattr(gallery, "raw_instagram", lambda intent: [])
    client = gallery.app.test_client()

    response = client.get("/?q=calm+forest+videos&sort=newest")
    assert response.status_code == 200
    assert b"Nature Gallery" in response.data
    assert b'id="columns"' in response.data
    assert b'id="sort-select"' in response.data
    assert b'id="origin-filter"' in response.data
    assert b'id="theme-toggle"' in response.data

    response = client.post("/cache/clear", data={"q": "calm forest videos"})
    assert response.status_code == 302


def test_first_run_redirects_to_settings(monkeypatch):
    monkeypatch.delenv("YT_KEY", raising=False)
    monkeypatch.setattr(gallery, "raw_youtube", lambda intent: [])
    client = gallery.app.test_client()
    response = client.get("/")
    assert response.status_code == 302
    assert "/settings" in response.headers["Location"]


def test_settings_page_and_save(monkeypatch, tmp_path):
    monkeypatch.setattr(gallery, "DATA_DIR", tmp_path)
    monkeypatch.delenv("YT_KEY", raising=False)
    client = gallery.app.test_client()

    page = client.get("/settings")
    assert page.status_code == 200
    assert b"No YouTube API key is set yet" in page.data

    saved = client.post("/settings", data={"YT_KEY": "test_key_123"})
    assert saved.status_code == 200
    assert (tmp_path / ".env").read_text(encoding="utf-8").strip() == "YT_KEY=test_key_123"
    assert os.environ["YT_KEY"] == "test_key_123"


def test_home_invalid_sort_falls_back(monkeypatch):
    monkeypatch.setattr(gallery, "raw_youtube", lambda intent: [])
    client = gallery.app.test_client()
    response = client.get("/?q=forest&sort=invalid")
    assert response.status_code == 200


def test_delete_download_route(monkeypatch, tmp_path):
    store = DownloadStore(tmp_path)
    (tmp_path / "dQw4w9WgXcQ.mp4").write_bytes(b"data")
    monkeypatch.setattr(gallery, "STORE", store)
    client = gallery.app.test_client()

    assert client.delete("/downloads/dQw4w9WgXcQ").status_code == 200
    assert client.delete("/downloads/dQw4w9WgXcQ").status_code == 404
    assert client.delete("/downloads/not_valid").status_code == 400


def test_background_download_job(monkeypatch):
    client = gallery.app.test_client()
    monkeypatch.setattr(gallery, "run_download", lambda job, video_id: job.update(state="done"))

    response = client.post(
        "/download",
        data={"url": "https://youtu.be/dQw4w9WgXcQ", "q": "forest"},
    )
    assert response.status_code == 302
    assert "job=" in response.headers["Location"]


def test_duplicate_download_reuses_active_job(monkeypatch):
    client = gallery.app.test_client()
    monkeypatch.setattr(gallery, "run_download", lambda job, video_id: None)

    first = client.post(
        "/download",
        data={"url": "https://youtu.be/dQw4w9WgXcQ", "q": "forest"},
    )
    second = client.post(
        "/download",
        data={"url": "https://youtu.be/dQw4w9WgXcQ", "q": "forest"},
    )
    assert first.headers["Location"] == second.headers["Location"]
