from __future__ import annotations

import json
import os
import sqlite3
import uuid
from typing import Any, Dict, List, Optional


class MultimodalDatabase:
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "multimodal_sequences.db")
        self.db_path = db_path
        self.init_database()

    def init_database(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS multimodal_sequences (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    description TEXT,
                    dataset_name TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    metadata TEXT
                )
                """
            )
            c.execute("CREATE INDEX IF NOT EXISTS idx_sequences_dataset_name ON multimodal_sequences(dataset_name)")
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS media_items (
                    id TEXT PRIMARY KEY,
                    sequence_id TEXT,
                    item_type TEXT,
                    content TEXT,
                    position INTEGER,
                    global_index INTEGER,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(sequence_id) REFERENCES multimodal_sequences(id) ON DELETE CASCADE
                )
                """
            )
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS global_media_index (
                    media_type TEXT PRIMARY KEY,
                    next_index INTEGER DEFAULT 0
                )
                """
            )
            c.execute("INSERT OR IGNORE INTO global_media_index(media_type, next_index) VALUES ('image', 0), ('video', 0), ('audio', 0), ('pdf', 0)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_media_items_sequence_id ON media_items(sequence_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_media_items_position ON media_items(sequence_id, position)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_media_items_global_index ON media_items(item_type, global_index)")
            conn.commit()

    def create_sequence(self, name: Optional[str] = None, description: Optional[str] = None, dataset_name: Optional[str] = None, metadata: Optional[Dict] = None) -> str:
        seq_id = str(uuid.uuid4())
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO multimodal_sequences(id, name, description, dataset_name, metadata) VALUES (?, ?, ?, ?, ?)",
                (seq_id, name, description, dataset_name, json.dumps(metadata or {})),
            )
            conn.commit()
        return seq_id

    def get_sequence(self, sequence_id: str) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            c.execute("SELECT * FROM multimodal_sequences WHERE id = ?", (sequence_id,))
            row = c.fetchone()
            if not row:
                return None
            c.execute("SELECT * FROM media_items WHERE sequence_id = ? ORDER BY position", (sequence_id,))
            items = [
                {
                    "id": r["id"],
                    "item_type": r["item_type"],
                    "content": r["content"],
                    "position": r["position"],
                    "global_index": r["global_index"],
                    "metadata": json.loads(r["metadata"]) if r["metadata"] else {},
                    "created_at": r["created_at"],
                }
                for r in c.fetchall()
            ]
            return {
                "id": row["id"],
                "name": row["name"],
                "description": row["description"],
                "dataset_name": row["dataset_name"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "metadata": json.loads(row["metadata"]) if row["metadata"] else {},
                "items": items,
            }

    def update_sequence(self, sequence_id: str, name: Optional[str] = None, description: Optional[str] = None, metadata: Optional[Dict] = None):
        fields, params = [], []
        if name is not None:
            fields.append("name = ?")
            params.append(name)
        if description is not None:
            fields.append("description = ?")
            params.append(description)
        if metadata is not None:
            fields.append("metadata = ?")
            params.append(json.dumps(metadata))
        if not fields:
            return
        fields.append("updated_at = CURRENT_TIMESTAMP")
        params.append(sequence_id)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(f"UPDATE multimodal_sequences SET {', '.join(fields)} WHERE id = ?", params)
            conn.commit()

    def delete_sequence(self, sequence_id: str):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM multimodal_sequences WHERE id = ?", (sequence_id,))
            conn.commit()

    def add_media_item(self, sequence_id: str, item_type: str, content: str, position: Optional[int] = None, metadata: Optional[Dict] = None) -> Dict[str, Any]:
        item_id = str(uuid.uuid4())
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            if position is None:
                c.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM media_items WHERE sequence_id = ?", (sequence_id,))
                position = c.fetchone()[0]
            global_index = None
            if item_type in {"image", "video", "audio", "pdf"}:
                global_index = self._allocate_global_index(c, item_type)
            c.execute(
                "INSERT INTO media_items(id, sequence_id, item_type, content, position, global_index, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (item_id, sequence_id, item_type, content, position, global_index, json.dumps(metadata or {})),
            )
            c.execute("UPDATE multimodal_sequences SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (sequence_id,))
            conn.commit()
        return {"item_id": item_id, "global_index": global_index}

    def remove_media_item(self, item_id: str):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT sequence_id FROM media_items WHERE id = ?", (item_id,))
            row = c.fetchone()
            if row:
                c.execute("DELETE FROM media_items WHERE id = ?", (item_id,))
                c.execute("UPDATE multimodal_sequences SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (row[0],))
                conn.commit()

    def list_sequences(self, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            c.execute(
                """
                SELECT s.*, COUNT(m.id) AS item_count
                FROM multimodal_sequences s
                LEFT JOIN media_items m ON s.id = m.sequence_id
                GROUP BY s.id
                ORDER BY s.updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            )
            return [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "description": r["description"],
                    "dataset_name": r["dataset_name"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "metadata": json.loads(r["metadata"]) if r["metadata"] else {},
                    "item_count": r["item_count"],
                }
                for r in c.fetchall()
            ]

    def search_sequences(self, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            c.execute(
                """
                SELECT s.*, COUNT(m.id) AS item_count
                FROM multimodal_sequences s
                LEFT JOIN media_items m ON s.id = m.sequence_id
                WHERE s.name LIKE ? OR s.description LIKE ?
                GROUP BY s.id
                ORDER BY s.updated_at DESC
                LIMIT ?
                """,
                (f"%{query}%", f"%{query}%", limit),
            )
            return [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "description": r["description"],
                    "dataset_name": r["dataset_name"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "metadata": json.loads(r["metadata"]) if r["metadata"] else {},
                    "item_count": r["item_count"],
                }
                for r in c.fetchall()
            ]

    def _allocate_global_index(self, cursor, media_type: str) -> int:
        cursor.execute("SELECT next_index FROM global_media_index WHERE media_type = ?", (media_type,))
        row = cursor.fetchone()
        if row is None:
            cursor.execute("INSERT INTO global_media_index(media_type, next_index) VALUES (?, 0)", (media_type,))
            current = 0
        else:
            current = row[0]
        cursor.execute("UPDATE global_media_index SET next_index = next_index + 1 WHERE media_type = ?", (media_type,))
        return current

    def get_media_by_global_index(self, media_type: str, global_index: int) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM media_items WHERE item_type = ? AND global_index = ?",
                (media_type, global_index),
            ).fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "sequence_id": row["sequence_id"],
                "item_type": row["item_type"],
                "content": row["content"],
                "position": row["position"],
                "global_index": row["global_index"],
                "metadata": json.loads(row["metadata"]) if row["metadata"] else {},
                "created_at": row["created_at"],
            }

    def get_sequences_by_dataset(self, dataset_name: str) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM multimodal_sequences WHERE dataset_name = ? ORDER BY created_at", (dataset_name,)).fetchall()
            return [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "description": r["description"],
                    "dataset_name": r["dataset_name"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "metadata": json.loads(r["metadata"]) if r["metadata"] else {},
                }
                for r in rows
            ]

    def dataset_exists(self, dataset_name: str) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT COUNT(*) FROM multimodal_sequences WHERE dataset_name = ?", (dataset_name,)).fetchone()
            return bool(row and row[0] > 0)


_db_instance: Optional[MultimodalDatabase] = None


def get_database() -> MultimodalDatabase:
    global _db_instance
    if _db_instance is None:
        _db_instance = MultimodalDatabase()
    return _db_instance

