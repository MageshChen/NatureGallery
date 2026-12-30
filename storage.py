"""In-memory TTL cache and local download-file helpers."""

import re
import threading
import time
from pathlib import Path

VIDEO_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov"}
YOUTUBE_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")


class TTLCache:
    """Thread-safe, size-bounded cache with per-entry expiry."""

    def __init__(self, ttl_seconds=15 * 60, max_entries=200):
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._entries = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            entry = self._entries.get(key)
            if not entry:
                return None
            stored_at, value = entry
            if time.monotonic() - stored_at >= self.ttl_seconds:
                del self._entries[key]
                return None
            # Refresh insertion order for LRU-ish eviction.
            self._entries[key] = (stored_at, value)
            return value

    def set(self, key, value):
        with self._lock:
            now = time.monotonic()
            self._entries[key] = (now, value)
            self._evict_locked()

    def get_or_load(self, key, loader):
        cached = self.get(key)
        if cached is not None:
            return cached
        value = loader()
        self.set(key, value)
        return value

    def clear(self):
        with self._lock:
            self._entries.clear()

    def _evict_locked(self):
        while len(self._entries) > self.max_entries:
            oldest_key = next(iter(self._entries))
            del self._entries[oldest_key]


class DownloadStore:
    """Manage locally saved YouTube videos under a single directory."""

    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(exist_ok=True)

    def is_valid_id(self, video_id):
        return bool(video_id and YOUTUBE_ID_RE.fullmatch(video_id))

    def files_for(self, video_id):
        if not self.is_valid_id(video_id):
            return []
        return [
            path
            for path in self.directory.glob(f"{video_id}.*")
            if path.is_file()
            and path.suffix.lower() in VIDEO_SUFFIXES
        ]

    def best_file_for(self, video_id):
        files = self.files_for(video_id)
        if not files:
            return None
        files.sort(
            key=lambda path: (
                path.suffix.lower() != ".mp4",
                -path.stat().st_mtime,
            )
        )
        return files[0]

    def recent(self, limit=30):
        files = [
            path
            for path in self.directory.iterdir()
            if path.is_file()
            and path.suffix.lower() in VIDEO_SUFFIXES
            and self.is_valid_id(path.stem)
        ]
        files.sort(key=lambda path: path.stat().st_mtime, reverse=True)
        return files[:limit]

    def delete(self, video_id):
        """Delete all files for a video ID. Returns number removed."""
        removed = 0
        for path in self.files_for(video_id):
            path.unlink()
            removed += 1
        return removed
