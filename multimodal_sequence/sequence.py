from __future__ import annotations

import base64
from typing import Any, Dict, Iterator, List, Optional, Union

from .database import get_database
from .downloader import get_media_downloader
from .items import Audio, Image, MediaItem, PDF, Text, Video
from .logging_utils import get_logger
from .markdown_renderer import get_markdown_renderer
from .utils import url_accessible

logger = get_logger()


class MultimodalSequence:
    def __init__(
        self,
        *items: Union[MediaItem, str],
        name: Optional[str] = None,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        auto_save: bool = True,
        dataset_name: Optional[str] = None,
    ):
        self._items: List[MediaItem] = []
        self.name = name
        self.description = description
        self.metadata = metadata or {}
        self.auto_save = auto_save
        self.dataset_name = dataset_name
        self._id: Optional[str] = None
        for item in items:
            self.append(item)
        if self.auto_save:
            self.save()

    @property
    def id(self) -> Optional[str]:
        return self._id

    def append(self, item: Union[MediaItem, str]) -> "MultimodalSequence":
        if isinstance(item, str):
            item = Text(item)
        if not isinstance(item, MediaItem):
            raise ValueError(f"invalid item type: {type(item)}")
        if not item.validate():
            raise ValueError(f"invalid media item: {item}")
        if isinstance(item.get_content(), str) and item.get_content().startswith(("http://", "https://")) and item.get_type() in {"image", "video", "audio", "pdf"}:
            if not url_accessible(item.get_content()):
                item = Text(f"<{item.get_type()}:No longer accessible in web>")
        self._items.append(item)
        if self._id and self.auto_save:
            self._persist_item(item)
            self.auto_update_markdown()
        return self

    def insert(self, index: int, item: Union[MediaItem, str]) -> "MultimodalSequence":
        if isinstance(item, str):
            item = Text(item)
        if not isinstance(item, MediaItem):
            raise ValueError(f"invalid item type: {type(item)}")
        if not item.validate():
            raise ValueError(f"invalid media item: {item}")
        self._items.insert(index, item)
        if self._id and self.auto_save:
            self._update_database()
            self.auto_update_markdown()
        return self

    def remove(self, item: MediaItem) -> "MultimodalSequence":
        if item in self._items:
            self._items.remove(item)
            if self._id and self.auto_save and item.id:
                get_database().remove_media_item(item.id)
                self.auto_update_markdown()
        return self

    def pop(self, index: int = -1) -> MediaItem:
        if not self._items:
            raise IndexError("sequence is empty")
        item = self._items.pop(index)
        if self._id and self.auto_save and item.id:
            get_database().remove_media_item(item.id)
        return item

    def clear(self) -> "MultimodalSequence":
        self._items.clear()
        if self._id and self.auto_save:
            sequence_data = get_database().get_sequence(self._id)
            if sequence_data:
                for item_data in sequence_data["items"]:
                    get_database().remove_media_item(item_data["id"])
        return self

    def multimodalize(self) -> "MultimodalSequence":
        import re

        token_pattern = re.compile(r"(<(image|video|audio|pdf):(No longer accessible in web|\d+)>)", re.I)
        new_seq = MultimodalSequence(
            name=f"{self.name}_multimodalized" if self.name else "multimodalized_sequence",
            description=f"Multimodalized version of sequence {self._id}" if self._id else "Multimodalized sequence",
            metadata={},
            auto_save=False,
            dataset_name=self.dataset_name,
        )
        local_map = self.get_media_references()
        metadata_map = self.metadata.get("media_reference_map") or self.metadata.get("restored_media_map") or {}
        for item in self._items:
            if item.get_type() == "text":
                text = item.get_content() or ""
                idx = 0
                for m in token_pattern.finditer(text):
                    prefix = text[idx:m.start()].strip()
                    if prefix:
                        new_seq.append(Text(prefix))
                    token_full, token_type, token_index_raw = m.group(1), m.group(2).lower(), m.group(3)
                    if token_index_raw.lower().startswith("no longer"):
                        new_seq.append(Text(token_full))
                    else:
                        media_obj = MediaItem.load_by_media_ref(token_full)
                        if media_obj is None:
                            content = local_map.get(token_type, {}).get(int(token_index_raw))
                            if not content:
                                for ref, info in metadata_map.items():
                                    if isinstance(info, dict) and info.get("type") == token_type and info.get("global_index") == int(token_index_raw):
                                        content = info.get("content")
                                        break
                            if content:
                                media_cls = {"image": Image, "video": Video, "audio": Audio, "pdf": PDF}[token_type]
                                media_obj = media_cls(content, metadata={"restored_from_token": True})
                        new_seq.append(media_obj if media_obj else Text(token_full))
                    idx = m.end()
                tail = text[idx:].strip()
                if tail:
                    new_seq.append(Text(tail))
            else:
                if isinstance(item.get_content(), str) and item.get_content().startswith(("http://", "https://")) and not url_accessible(item.get_content()):
                    new_seq.append(Text(f"<{item.get_type()}:No longer accessible in web>"))
                else:
                    new_seq.append(self._copy_media_item(item))
        new_seq.metadata["multimodalized_from"] = self._id
        new_seq.metadata["restored_media_map"] = new_seq.get_media_references()
        return new_seq

    def textualize(self) -> "MultimodalSequence":
        parts = []
        for item in self._items:
            if item.get_type() == "text":
                text = item.get_content()
                if text and text.strip():
                    parts.append(text.strip())
            else:
                if isinstance(item.get_content(), str) and item.get_content().startswith(("http://", "https://")) and not url_accessible(item.get_content()):
                    parts.append(f"<{item.get_type()}:No longer accessible in web>")
                elif item.global_index is None:
                    raise ValueError("There is no global index for this mms")
                else:
                    parts.append(f"<{item.get_type()}:{item.global_index}>")
        new_seq = MultimodalSequence(
            name=f"{self.name}_textualized" if self.name else "textualized_sequence",
            description=f"Textualized version of sequence {self._id}" if self._id else "Textualized sequence",
            metadata={},
            auto_save=False,
            dataset_name=self.dataset_name,
        )
        if parts:
            new_seq.append(Text(" ".join(parts).strip()))
        new_seq.metadata["textualized_from"] = self._id
        new_seq.metadata["media_reference_map"] = self.get_media_references()
        return new_seq

    def __len__(self) -> int:
        return len(self._items)

    def __getitem__(self, index: Union[int, slice]) -> Union[MediaItem, List[MediaItem]]:
        return self._items[index]

    def __setitem__(self, index: int, item: Union[MediaItem, str]):
        if isinstance(item, str):
            item = Text(item)
        if not isinstance(item, MediaItem) or not item.validate():
            raise ValueError("invalid item")
        old_item = self._items[index]
        self._items[index] = item
        if self._id and self.auto_save:
            if old_item.id:
                get_database().remove_media_item(old_item.id)
            self._update_database()

    def __delitem__(self, index: int):
        item = self._items[index]
        del self._items[index]
        if self._id and self.auto_save and item.id:
            get_database().remove_media_item(item.id)

    def __iter__(self) -> Iterator[MediaItem]:
        return iter(self._items)

    def __contains__(self, item: MediaItem) -> bool:
        return item in self._items

    def __add__(self, other: "MultimodalSequence") -> "MultimodalSequence":
        if not isinstance(other, MultimodalSequence):
            raise TypeError("can only add MultimodalSequence")
        new_sequence = MultimodalSequence(
            name=f"{self.name or 'Sequence1'} + {other.name or 'Sequence2'}",
            description=f"{self.description or ''} | {other.description or ''}",
            metadata={"source_sequences": [self._id, other._id]},
            auto_save=False,
        )
        for seq in (self, other):
            for item in seq._items:
                new_sequence._items.append(self._copy_media_item(item))
        return new_sequence

    def __iadd__(self, other: "MultimodalSequence") -> "MultimodalSequence":
        if not isinstance(other, MultimodalSequence):
            raise TypeError("can only add MultimodalSequence")
        for item in other._items:
            self.append(self._copy_media_item(item))
        return self

    def _copy_media_item(self, item: MediaItem) -> MediaItem:
        cls_map = {"image": Image, "video": Video, "audio": Audio, "pdf": PDF, "text": Text}
        copied = cls_map.get(item.get_type(), Text)(item.get_content(), metadata=item.get_metadata())
        return copied

    def _persist_item(self, item: MediaItem):
        result = get_database().add_media_item(self._id, item.get_type(), item.get_content(), metadata=item.get_metadata())
        item.id = result["item_id"]
        item.global_index = result["global_index"]

    def _update_database(self):
        if not self._id:
            return
        db = get_database()
        sequence_data = db.get_sequence(self._id)
        if sequence_data:
            for item_data in sequence_data["items"]:
                db.remove_media_item(item_data["id"])
        for item in self._items:
            self._persist_item(item)

    def get_items(self) -> List[MediaItem]:
        return self._items.copy()

    def get_items_by_type(self, item_type: str) -> List[MediaItem]:
        return [item for item in self._items if item.get_type() == item_type]

    def get_text_content(self) -> str:
        return " ".join(item.get_content() for item in self.get_items_by_type("text"))

    def validate(self) -> bool:
        return all(item.validate() for item in self._items)

    def save(self, name: Optional[str] = None, description: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None) -> str:
        db = get_database()
        if name is not None:
            self.name = name
        if description is not None:
            self.description = description
        if metadata is not None:
            self.metadata = metadata
        if self._id is None:
            self._id = db.create_sequence(self.name, self.description, self.dataset_name, self.metadata)
            for item in self._items:
                self._persist_item(item)
        else:
            db.update_sequence(self._id, self.name, self.description, self.metadata)
        if self.auto_save:
            self.auto_update_markdown()
        return self._id

    def delete(self):
        if self._id:
            get_database().delete_sequence(self._id)
            self._id = None
            for item in self._items:
                item.id = None

    @classmethod
    def load(cls, sequence_id: str) -> Optional["MultimodalSequence"]:
        data = get_database().get_sequence(sequence_id)
        if not data:
            return None
        seq = cls(
            name=data["name"],
            description=data["description"],
            metadata=data["metadata"],
            auto_save=False,
            dataset_name=data.get("dataset_name"),
        )
        seq._id = sequence_id
        for item_data in data["items"]:
            cls_map = {"image": Image, "video": Video, "audio": Audio, "pdf": PDF, "text": Text}
            item_cls = cls_map.get(item_data["item_type"])
            if not item_cls:
                continue
            item = item_cls(item_data["content"], metadata=item_data["metadata"])
            item.id = item_data["id"]
            item.global_index = item_data.get("global_index")
            seq._items.append(item)
        seq.auto_save = True
        return seq

    @classmethod
    def list_all(cls, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        return get_database().list_sequences(limit, offset)

    @classmethod
    def search(cls, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        return get_database().search_sequences(query, limit)

    @classmethod
    def load_dataset(cls, dataset_name: str) -> List["MultimodalSequence"]:
        return [s for s in (cls.load(info["id"]) for info in get_database().get_sequences_by_dataset(dataset_name)) if s]

    @classmethod
    def dataset_exists_in_cache(cls, dataset_name: str) -> bool:
        return get_database().dataset_exists(dataset_name)

    @classmethod
    def concat_sequences(cls, *sequences: "MultimodalSequence", name: Optional[str] = None, description: Optional[str] = None, auto_save: bool = False) -> "MultimodalSequence":
        if not sequences:
            raise ValueError("at least one sequence is required")
        for seq in sequences:
            if not isinstance(seq, MultimodalSequence):
                raise TypeError(f"expected MultimodalSequence, got {type(seq)}")
        result = cls(name=name or f"Concatenated_{len(sequences)}_sequences", description=description or f"Concatenated {len(sequences)} sequences", auto_save=auto_save)
        source_info = []
        total_items = 0
        for seq in sequences:
            for item in seq._items:
                result._items.append(result._copy_media_item(item))
            source_info.append({"id": seq._id, "name": seq.name, "items_count": len(seq._items)})
            total_items += len(seq._items)
        result.metadata.update({"concatenated_from": source_info, "total_source_sequences": len(sequences), "total_items": total_items, "created_by": "concat_sequences"})
        return result

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "name": self.name,
            "description": self.description,
            "metadata": self.metadata,
            "items": [
                {"id": item.id, "type": item.get_type(), "content": item.get_content(), "metadata": item.get_metadata()}
                for item in self._items
            ],
        }

    def get_media_reference_map(self) -> Dict[str, Dict[int, str]]:
        media_map: Dict[str, Dict[int, str]] = {}
        for item in self._items:
            if item.get_type() in {"image", "video", "audio", "pdf"} and item.global_index is not None:
                media_map[f"<{item.get_type()}:{item.global_index}>"] = {
                    "type": item.get_type(),
                    "content": item.get_content(),
                    "metadata": item.get_metadata(),
                    "id": item.id,
                    "global_index": item.global_index,
                }
        return media_map

    def get_media_references(self) -> Dict[str, Dict[int, str]]:
        refs = {"image": {}, "video": {}, "audio": {}, "pdf": {}}
        for item in self._items:
            if item.get_type() in refs and item.global_index is not None:
                refs[item.get_type()][item.global_index] = item.get_content()
        return refs

    def to_mllm_content(self) -> List[Dict[str, Any]]:
        content_list: List[Dict[str, Any]] = []
        for item in self._items:
            if item.get_type() == "text":
                content_list.append({"type": "text", "text": item.get_content()})
            elif item.get_type() in {"image", "pdf"}:
                if item.global_index is not None:
                    content_list.append({"type": "text", "text": f"<{item.get_type()}:{item.global_index}>"})
                if item.get_content().startswith(("http://", "https://")):
                    content_list.append({"type": item.get_type(), "url": item.get_content()})
                else:
                    mime = self._get_mime_type(item.get_content(), item.get_type())
                    data = self._get_base64_data(item.get_content())
                    if mime and data and not data.startswith("["):
                        content_list.append({"type": item.get_type(), "base64": data, "mime_type": mime})
            else:
                if item.global_index is not None:
                    content_list.append({"type": "text", "text": f"<{item.get_type()}:{item.global_index}>"})
                mime = self._get_mime_type(item.get_content(), item.get_type())
                data = self._get_base64_data(item.get_content())
                if mime and data and not data.startswith("["):
                    content_list.append({"type": item.get_type(), "base64": data, "mime_type": mime})
        return content_list

    def _get_mime_type(self, file_path: str, media_type: str) -> Optional[str]:
        from pathlib import Path
        from urllib.parse import urlparse
        ext = Path(urlparse(file_path).path if file_path.startswith(("http://", "https://")) else file_path).suffix.lower()
        mime_map = {
            "image": {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp"},
            "audio": {".mp3": "audio/mpeg", ".mpeg": "audio/mpeg", ".wav": "audio/wav", ".flac": "audio/flac", ".aac": "audio/aac", ".ogg": "audio/ogg", ".wma": "audio/x-ms-wma", ".m4a": "audio/mp4"},
            "video": {".mp4": "video/mp4", ".avi": "video/x-msvideo", ".mov": "video/quicktime", ".mkv": "video/x-matroska", ".wmv": "video/x-ms-wmv", ".flv": "video/x-flv", ".webm": "video/webm", ".m4v": "video/x-m4v"},
            "pdf": {".pdf": "application/pdf"},
        }
        return mime_map.get(media_type, {}).get(ext)

    def _get_base64_data(self, file_path: str) -> Optional[str]:
        if file_path.startswith(("http://", "https://")):
            try:
                import requests
                resp = requests.get(file_path, timeout=30)
                resp.raise_for_status()
                return base64.b64encode(resp.content).decode("utf-8")
            except Exception as e:
                return f"[URL download failed: {e}]"
        try:
            with open(file_path, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
        except Exception as e:
            return f"[Error: {e}]"

    def to_markdown(self) -> str:
        return get_markdown_renderer().sequence_to_markdown(self)

    def save_markdown(self, filename: Optional[str] = None) -> str:
        path = get_markdown_renderer().save_markdown(self, filename)
        if self.auto_save and self._id:
            self.metadata.setdefault("markdown_files", [])
            if path not in self.metadata["markdown_files"]:
                self.metadata["markdown_files"].append(path)
                get_database().update_sequence(self._id, metadata=self.metadata)
        return path

    def get_markdown_path(self) -> Optional[str]:
        return get_markdown_renderer().get_markdown_path(self)

    def update_markdown(self) -> str:
        return self.save_markdown()

    def delete_markdown(self) -> bool:
        success = get_markdown_renderer().delete_markdown(self)
        if success and self.auto_save and self._id and "markdown_files" in self.metadata:
            path = self.get_markdown_path()
            if path in self.metadata["markdown_files"]:
                self.metadata["markdown_files"].remove(path)
                get_database().update_sequence(self._id, metadata=self.metadata)
        return success

    def preview_markdown(self) -> str:
        return self.to_markdown()

    def auto_update_markdown(self):
        if self.auto_save and self._id:
            self.update_markdown()
