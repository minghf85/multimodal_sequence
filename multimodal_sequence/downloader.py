from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .logging_utils import get_logger

logger = get_logger()


class MediaDownloader:
    def __init__(self, temp_dir: str = "temp"):
        self.temp_dir = Path(temp_dir)
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    def is_url(self, content: str) -> bool:
        return content.startswith(("http://", "https://"))

    def should_download(self, media_type: str, content: str) -> bool:
        return media_type in {"audio", "video"} and self.is_url(content)

    def find_existing_by_url(self, url: str, media_type: str) -> Optional[Path]:
        for file_path in self.temp_dir.iterdir():
            if not file_path.is_file():
                continue
            if media_type == "audio" and file_path.suffix.lower() not in {".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"}:
                continue
            if media_type == "video" and file_path.suffix.lower() not in {".mp4", ".avi", ".mov", ".mkv", ".wmv", ".flv", ".webm", ".m4v"}:
                continue
            meta_path = file_path.with_suffix(file_path.suffix + ".meta")
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    if meta.get("original_url") == url:
                        return file_path
                except Exception:
                    pass
        return None

    def download_media(self, url: str, media_type: str, item_id: Optional[str] = None) -> Optional[str]:
        existing = self.find_existing_by_url(url, media_type)
        if existing:
            return str(existing)

        item_id = item_id or str(uuid.uuid4())
        suffix = Path(urlparse(url).path).suffix or (".mp3" if media_type == "audio" else ".mp4")
        local_path = self.temp_dir / f"{item_id}{suffix}"
        req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(req, timeout=30) as resp, open(local_path, "wb") as f:
            f.write(resp.read())
        local_path.with_suffix(local_path.suffix + ".meta").write_text(json.dumps({"original_url": url}), encoding="utf-8")
        return str(local_path.absolute())


_downloader_instance: Optional[MediaDownloader] = None


def get_media_downloader() -> MediaDownloader:
    global _downloader_instance
    if _downloader_instance is None:
        _downloader_instance = MediaDownloader()
    return _downloader_instance

