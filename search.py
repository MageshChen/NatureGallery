"""Natural-language intent parsing and media search providers."""

import re
from datetime import datetime, timezone

import requests

MOODS = {
    "calm": [
        "calm", "relaxing", "peaceful", "quiet", "gentle", "soothing",
        "sleepy", "tired", "stressed", "relax",
    ],
    "energetic": [
        "energetic", "exciting", "adventure", "fast", "action",
        "thrilling", "wild", "excited",
    ],
    "inspiring": [
        "inspiring", "beautiful", "amazing", "majestic", "breathtaking",
        "motivating",
    ],
    "cozy": ["cozy", "warm", "rainy", "soft", "comforting"],
}

SUBJECTS = {
    "forest": ["forest", "forests", "woods", "jungle"],
    "river": ["river", "rivers", "stream", "creek"],
    "mountains": ["mountain", "mountains", "himalaya", "himalayas"],
    "waterfall": ["waterfall", "waterfalls"],
    "ocean": ["ocean", "sea", "waves"],
    "deepwater": ["deepwater", "deep water", "underwater"],
    "wildlife": ["wildlife", "animal", "animals"],
    "birds": ["bird", "birds"],
    "sunset": ["sunset", "sunrise"],
    "rain": ["rain", "rainfall", "monsoon"],
    "snow": ["snow", "winter"],
    "desert": ["desert", "dunes"],
    "beach": ["beach", "coast"],
    "night sky": ["night sky", "stars", "milky way"],
    "flowers": ["flower", "flowers"],
    "canyon": ["canyon", "canyons"],
    "clouds": ["cloud", "clouds"],
    "autumn": ["autumn", "fall leaves"],
    "coral reef": ["coral", "coral reef", "reef"],
}

EXCLUDES = {
    "people": ["people", "person", "human", "humans", "man", "woman"],
    "music": ["music", "song", "soundtrack"],
    "talking": ["talking", "speech", "podcast", "interview"],
}

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

GRAPH = "https://graph.facebook.com/v25.0"
YOUTUBE_SEARCH = "https://www.googleapis.com/youtube/v3/search"
YOUTUBE_VIDEOS = "https://www.googleapis.com/youtube/v3/videos"


def get_json(url, **params):
    """GET a JSON endpoint without ever putting secrets in an exception message."""
    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    return response.json()


def contains_term(text, words):
    return any(re.search(rf"\b{re.escape(word)}\b", text) for word in words)


def parse_number(value):
    """Convert a number written as digits or as an English word."""
    if value in NUMBER_WORDS:
        return NUMBER_WORDS[value]
    return int(value)


def parse_duration(text):
    """Extract (max_seconds, min_seconds) from duration phrases."""
    number = r"(\d+|" + "|".join(NUMBER_WORDS) + r")"
    unit = r"(seconds?|secs?|s|minutes?|mins?|m)\b"
    max_seconds = None
    min_seconds = None

    max_patterns = [
        rf"\b(?:under|below|less than|shorter than|at most|maximum|max|up to|no longer than)\s+{number}\s*{unit}",
        rf"\b{number}\s*{unit}\s*(?:or less|or under|max|maximum)\b",
        rf"\b(?:under|less than|shorter than|at most|up to)\s+{number}\s*(?::|m|min)\b",
    ]
    for pattern in max_patterns:
        match = re.search(pattern, text)
        if match:
            amount = parse_number(match.group(1))
            found_unit = match.group(2)
            max_seconds = amount * 60 if found_unit.startswith("m") else amount
            break

    min_patterns = [
        rf"\b(?:over|above|more than|longer than|at least|minimum|min|no shorter than)\s+{number}\s*{unit}",
    ]
    for pattern in min_patterns:
        match = re.search(pattern, text)
        if match:
            amount = parse_number(match.group(1))
            found_unit = match.group(2)
            min_seconds = amount * 60 if found_unit.startswith("m") else amount
            break

    if re.search(r"\b(short|quick|brief)\b", text):
        max_seconds = max_seconds or 180
    if re.search(r"\b(long|full-length)\b", text):
        min_seconds = min_seconds or 240

    return max_seconds, min_seconds


CONTROL_PHRASES = [
    r"\b(?:only youtube|youtube only|from youtube|youtube)\b",
    r"\b(?:only instagram|instagram only|from instagram|instagram)\b",
    r"\b(?:only reels|reels only|reels)\b",
    r"\b(?:no|without|avoid|exclude|not)\s+(?:\w+\s+){0,2}"
    r"(?:" + "|".join(word for words in EXCLUDES.values() for word in words) + r")\b",
    r"\b(?:under|below|less than|shorter than|at most|maximum|max|up to|no longer than)\s+"
    r"(?:\d+|" + "|".join(NUMBER_WORDS) + r")\s*(?:seconds?|secs?|s|minutes?|mins?|m)?\b",
    r"\b(?:\d+|" + "|".join(NUMBER_WORDS) + r")\s*(?:seconds?|secs?|s|minutes?|mins?|m)\s*"
    r"(?:or less|or under|max|maximum)\b",
    r"\b(?:over|above|more than|longer than|at least|minimum|min|no shorter than)\s+"
    r"(?:\d+|" + "|".join(NUMBER_WORDS) + r")\s*(?:seconds?|secs?|s|minutes?|mins?|m)?\b",
    r"\b(?:short|quick|brief|long|full-length|videos?|clips?|show me|find|i want|i feel|want)\b",
    r"\b(?:stressed|tired|relaxed|calm|excited)\b",
]


def freeform_query(text):
    """Reduce a free-form prompt to a compact search phrase."""
    cleaned = text.lower()
    for pattern in CONTROL_PHRASES:
        cleaned = re.sub(pattern, " ", cleaned)
    cleaned = re.sub(r"[^a-z0-9\s-]", " ", cleaned)
    words = cleaned.split()
    return " ".join(words[:10]) or text[:100]


def interpret_prompt(value):
    """Turn a natural-language request into search and filter settings."""
    text = " ".join((value or "").lower().strip().split())

    if not text:
        text = "calm forest videos"

    if len(text) > 300:
        raise ValueError("Please enter no more than 300 characters.")

    moods = [
        mood for mood, words in MOODS.items()
        if contains_term(text, words)
    ]
    subjects = [
        subject for subject, words in SUBJECTS.items()
        if contains_term(text, words)
    ]

    excluded = []
    for group, words in EXCLUDES.items():
        pattern = (
            r"\b(?:no|without|avoid|exclude|not)\b"
            r"(?:\s+\w+){0,2}"
            r"\s+(?:"
            + "|".join(re.escape(word) for word in words)
            + r")\b"
        )
        if re.search(pattern, text):
            excluded.append(group)

    max_seconds, min_seconds = parse_duration(text)

    source = "both"
    if re.search(r"\b(?:only youtube|youtube only|from youtube|youtube)\b", text):
        source = "youtube"
    elif re.search(
        r"\b(?:only instagram|instagram only|from instagram|instagram)\b",
        text,
    ):
        source = "instagram"

    only_reels = bool(re.search(r"\b(?:only reels|reels only|reels)\b", text))
    if only_reels:
        source = "instagram"

    if moods or subjects:
        query = " ".join(moods[:1] + subjects[:3])
    else:
        query = freeform_query(text)

    return {
        "original": text,
        "query": query,
        "moods": moods,
        "subjects": subjects,
        "excluded": excluded,
        "max_seconds": max_seconds,
        "min_seconds": min_seconds,
        "source": source,
        "only_reels": only_reels,
    }


def duration_seconds(value):
    """Convert an ISO 8601 YouTube duration to seconds."""
    match = re.fullmatch(
        r"P(?:(?P<days>\d+)D)?"
        r"(?:T(?:(?P<hours>\d+)H)?"
        r"(?:(?P<minutes>\d+)M)?"
        r"(?:(?P<seconds>\d+)S)?)?",
        value or "",
    )
    if not match or match.group(0) == "P":
        return 0
    parts = {
        name: int(number or 0)
        for name, number in match.groupdict().items()
    }
    return (
        parts["days"] * 86400
        + parts["hours"] * 3600
        + parts["minutes"] * 60
        + parts["seconds"]
    )


AI_SIGNALS = [
    "ai generated", "ai-generated", "ai video", "ai art", "ai voice",
    "ai music", "ai avatar", "ai short", "made with ai", "created with ai",
    "generated by ai", "midjourney", "stable diffusion", "sora",
    "veo 2", "veo 3", "runway", "kling ai", "luma ai", "pika labs",
    "heygen", "elevenlabs", "deepfake", "synthetic media", "text to video",
    "text-to-video", "voice clone", "neural render", "ai film",
    "#ai", "#aigenerated", "#aiart", "#aivideo", "#midjourney", "#sora",
    "#deepfake", "#aishort", "#aivoice",
    # Transliterated / non-English markers common in devotional & shorts content.
    "ai video tamil", "ai tamil", "ai devotional", "ai bhakti",
    "\u0907\u0902\u0924\u094d\u0930\u093f\u0915\u094d\u0937\u093e",  # इंत्रिक्षा (AI in Hindi)
    "ai\u0927\u092e\u093f\u0932",  # aiતમિલ
]


def ai_signal(text):
    """Return a matched AI-generation keyword, or None.

    YouTube/Instagram do not expose an official AI-generated flag, so this is
    only a text heuristic: a match means 'Likely AI', never 'Original'.
    """
    lowered = (text or "").lower()
    for signal in AI_SIGNALS:
        if re.search(rf"(?<![a-z0-9]){re.escape(signal)}(?![a-z0-9])", lowered):
            return signal
    return None


def format_date(value):
    """Format an ISO date/timestamp as YYYY-MM-DD, or return empty string."""
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.date().isoformat()
    except (ValueError, AttributeError):
        return ""


def fetch_youtube_raw(query, api_key):
    """Fetch raw YouTube results for a query. Cached by query only (quota-friendly)."""
    if not api_key:
        return []

    data = get_json(
        YOUTUBE_SEARCH,
        key=api_key,
        q=query,
        part="snippet",
        type="video",
        maxResults=50,
        safeSearch="strict",
    )

    candidates = []
    for item in data.get("items", []):
        video_id = item.get("id", {}).get("videoId")
        snippet = item.get("snippet", {})
        if not video_id:
            continue

        thumbnails = snippet.get("thumbnails", {})
        thumbnail = (
            thumbnails.get("high")
            or thumbnails.get("medium")
            or thumbnails.get("default")
            or {}
        )
        candidates.append({
            "id": video_id,
            "title": snippet.get("title", "YouTube video"),
            "description": snippet.get("description", ""),
            "channel": snippet.get("channelTitle", ""),
            "published": snippet.get("publishedAt", ""),
            "poster": thumbnail.get("url"),
        })

    if not candidates:
        return []

    details = get_json(
        YOUTUBE_VIDEOS,
        key=api_key,
        id=",".join(item["id"] for item in candidates),
        part="contentDetails",
    )
    durations = {
        item["id"]: duration_seconds(
            item.get("contentDetails", {}).get("duration")
        )
        for item in details.get("items", [])
    }

    results = []
    for item in candidates:
        seconds = durations.get(item["id"], 0)
        searchable_text = f"{item['title']} {item['description']} {item['channel']}"
        results.append({
            "source": "YouTube",
            "kind": "SHORT" if 0 < seconds <= 180 else "VIDEO",
            "video_id": item["id"],
            "title": item["title"],
            "duration": seconds or None,
            "src": None,
            "poster": item["poster"],
            "link": f"https://youtu.be/{item['id']}",
            "embed": "https://www.youtube-nocookie.com/embed/" + item["id"],
            "channel": item["channel"],
            "published": format_date(item["published"]),
            "searchable_text": searchable_text,
            "ai_signal": ai_signal(searchable_text),
        })

    return results


INSTAGRAM_HASHTAGS = {
    "night sky": "nightsky",
    "deepwater": "underwater",
    "coral reef": "coralreef",
    "mountains": "mountains",
    "wildlife": "wildlife",
    "waterfall": "waterfall",
    "forest": "forest",
    "ocean": "ocean",
    "sunset": "sunset",
    "flowers": "flowers",
}


def instagram_hashtag(subject):
    key = (subject or "").strip().lower()
    if key in INSTAGRAM_HASHTAGS:
        return INSTAGRAM_HASHTAGS[key]
    return re.sub(r"[^a-z0-9_]", "", key.replace(" ", ""))


def fetch_instagram_raw(subject, user_id, access_token):
    """Fetch raw Instagram hashtag media. Cached by hashtag only."""
    if not user_id or not access_token:
        return []

    hashtag = instagram_hashtag(subject)
    if not hashtag:
        return []

    auth = {"user_id": user_id, "access_token": access_token}
    found = get_json(
        f"{GRAPH}/ig_hashtag_search",
        q=hashtag,
        **auth,
    ).get("data", [])
    if not found:
        return []

    hashtag_id = found[0]["id"]
    media = []
    failures = []

    for endpoint in ("top_media", "recent_media"):
        try:
            response = get_json(
                f"{GRAPH}/{hashtag_id}/{endpoint}",
                fields=(
                    "id,media_type,media_url,thumbnail_url,"
                    "permalink,caption,timestamp,username"
                ),
                limit=25,
                **auth,
            )
            media.extend(response.get("data", []))
        except requests.RequestException as error:
            failures.append(error)

    if not media and failures:
        raise failures[0]

    results = []
    seen = set()
    for item in media:
        permalink = item.get("permalink")
        item_id = item.get("id") or permalink
        media_type = item.get("media_type")
        if not permalink or not item_id or item_id in seen:
            continue
        if media_type not in {"IMAGE", "VIDEO"}:
            continue

        is_reel = media_type == "VIDEO" and "/reel/" in permalink
        caption = item.get("caption") or ""
        channel = item.get("username") or ""
        searchable_text = f"{caption} {channel}"

        seen.add(item_id)
        results.append({
            "source": "Instagram",
            "kind": "REEL" if is_reel else media_type,
            "video_id": None,
            "title": caption or "Instagram post",
            "duration": None,
            "src": item.get("media_url"),
            "poster": item.get("thumbnail_url"),
            "link": permalink,
            "embed": None,
            "channel": channel,
            "published": format_date(item.get("timestamp")),
            "searchable_text": searchable_text,
            "ai_signal": ai_signal(searchable_text),
        })

    return results


def normalize_title(title):
    """Collapse whitespace/punctuation so duplicate uploads are detected."""
    cleaned = re.sub(r"[^\w\s]", " ", (title or "").lower())
    return " ".join(cleaned.split())


def filter_and_rank_items(items, intent, sort="relevance", max_per_channel=3):
    """Apply exclusions, duration, deduplication, per-channel cap and sorting.

    Pure function so all search behaviour can be unit-tested offline.
    """
    filtered = []

    for item in items:
        searchable = item.get("searchable_text") or item.get("title", "")
        if any(
            contains_term(searchable.lower(), EXCLUDES[group])
            for group in intent["excluded"]
        ):
            continue

        duration = item.get("duration")
        if intent["max_seconds"] and duration and duration > intent["max_seconds"]:
            continue
        if intent["min_seconds"] and (not duration or duration < intent["min_seconds"]):
            continue

        if intent["only_reels"] and item["kind"] != "REEL":
            continue

        filtered.append(item)

    # Deduplicate by (normalized title, channel), and by video_id/permalink.
    deduped = []
    seen_keys = set()
    seen_ids = set()
    channel_counts = {}

    for item in filtered:
        ident = item.get("video_id") or item.get("link")
        if ident in seen_ids:
            continue
        key = (normalize_title(item.get("title")), (item.get("channel") or "").lower())
        if key in seen_keys:
            continue
        channel = key[1]
        if channel and channel_counts.get(channel, 0) >= max_per_channel:
            continue

        seen_ids.add(ident)
        seen_keys.add(key)
        if channel:
            channel_counts[channel] = channel_counts.get(channel, 0) + 1
        deduped.append({k: v for k, v in item.items() if k != "searchable_text"})

    if sort == "newest":
        deduped.sort(key=lambda x: x.get("published") or "", reverse=True)
    elif sort == "oldest":
        deduped.sort(key=lambda x: x.get("published") or "9999-99-99")
    elif sort == "shortest":
        deduped.sort(key=lambda x: x.get("duration") or 10**9)
    elif sort == "longest":
        deduped.sort(key=lambda x: -(x.get("duration") or 0))

    return deduped
