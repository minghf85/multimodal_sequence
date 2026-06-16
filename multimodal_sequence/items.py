from __future__ import annotations

import os
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Optional

from .logging_utils import get_logger

logger = get_logger()


class MediaItem(ABC):
    def __init__(self, content: str, metadata: Optional[Dict[str, Any]] = None):
        self.content = self._normalize_content(content)
        self.metadata = metadata or {}
        self.id: Optional[str] = None
        self.global_index: Optional[int] = None

    def _normalize_content(self, content: str) -> str:
        if content.startswith(("http://", "https://", "ftp://", "ftps://")):
            return content
        try:
            path = Path(content)
            return path.resolve().as_posix() if not path.is_absolute() else path.as_posix()
        except Exception:
            return content

    @classmethod
    def load_by_media_ref(cls, media_ref: str) -> Optional["MediaItem"]:
        import re
        from .database import get_database

        m = re.match(r"^<(image|video|audio|pdf):(\d+)>$", media_ref.strip(), re.I)
        if not m:
            raise ValueError(f"invalid media ref: {media_ref}")
        media_type = m.group(1).lower()
        global_index = int(m.group(2))
        row = get_database().get_media_by_global_index(media_type, global_index)
        if not row:
            return None
        cls_map = {"image": Image, "video": Video, "audio": Audio, "pdf": PDF}
        item = cls_map[media_type](row["content"], metadata=row.get("metadata"))
        item.id = row["id"]
        item.global_index = row["global_index"]
        return item

    @abstractmethod
    def get_type(self) -> str:
        raise NotImplementedError

    def get_content(self) -> str:
        return self.content

    def get_metadata(self) -> Dict[str, Any]:
        return dict(self.metadata)

    def validate(self) -> bool:
        return bool(self.content)


class Image(MediaItem):
    def __init__(self, content: str, alt_text: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None):
        super().__init__(content, metadata)
        if alt_text:
            self.metadata["alt_text"] = alt_text

    def get_type(self) -> str:
        return "image"

    def validate(self) -> bool:
        if not super().validate():
            return False
        if self.content.startswith(("http://", "https://")):
            return True
        return os.path.isfile(self.content) and Path(self.content).suffix.lower() in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg"}


class Video(MediaItem):
    def __init__(self, content: str, duration: Optional[float] = None, metadata: Optional[Dict[str, Any]] = None):
        super().__init__(content, metadata)
        if duration is not None:
            self.metadata["duration"] = duration

    def get_type(self) -> str:
        return "video"

    def validate(self) -> bool:
        if not super().validate():
            return False
        if self.content.startswith(("http://", "https://")):
            return True
        return os.path.isfile(self.content) and Path(self.content).suffix.lower() in {".mp4", ".avi", ".mov", ".mkv", ".wmv", ".flv", ".webm", ".m4v"}


class Audio(MediaItem):
    def __init__(self, content: str, duration: Optional[float] = None, metadata: Optional[Dict[str, Any]] = None):
        super().__init__(content, metadata)
        if duration is not None:
            self.metadata["duration"] = duration

    def get_type(self) -> str:
        return "audio"

    def validate(self) -> bool:
        if not super().validate():
            return False
        if self.content.startswith(("http://", "https://")):
            return True
        return os.path.isfile(self.content) and Path(self.content).suffix.lower() in {".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"}


class PDF(MediaItem):
    def __init__(self, content: str, title: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None):
        super().__init__(content, metadata)
        if title:
            self.metadata["title"] = title

    def get_type(self) -> str:
        return "pdf"

    def validate(self) -> bool:
        if not super().validate():
            return False
        if self.content.startswith(("http://", "https://")):
            return True
        return os.path.isfile(self.content) and Path(self.content).suffix.lower() == ".pdf"


class Text(MediaItem):
    def __init__(self, content: str, language: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None):
        self.content = content
        self.metadata = metadata or {}
        self.id = None
        self.global_index = None
        if language:
            self.metadata["language"] = language

    def get_type(self) -> str:
        return "text"

    def validate(self) -> bool:
        return bool(self.content and self.content.strip())

    def get_word_count(self) -> int:
        return len(self.content.split())

    def get_char_count(self) -> int:
        return len(self.content)

