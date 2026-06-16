from __future__ import annotations

import datetime
import os
from pathlib import Path
from typing import Optional


class MarkdownRenderer:
    def __init__(self, mds_dir: Optional[str] = None):
        if mds_dir is None:
            mds_dir = str(Path(__file__).resolve().parent / "mds")
        self.mds_dir = Path(mds_dir)
        self.mds_dir.mkdir(parents=True, exist_ok=True)

    def sequence_to_markdown(self, sequence) -> str:
        lines = []
        if sequence.name:
            lines.append(f"# {sequence.name}")
            lines.append("")
        if sequence.description:
            lines.append(sequence.description)
            lines.append("")
        items = sequence.get_items()
        if not items:
            lines.append("*empty sequence*")
        else:
            for item in items:
                rendered = self._render_simple_item(item)
                if rendered:
                    lines.append(rendered)
                    lines.append("")
        while lines and lines[-1] == "":
            lines.pop()
        return "\n".join(lines)

    def _render_simple_item(self, item) -> str:
        if item.get_type() == "text":
            return item.get_content()
        content = item.get_content()
        alt_text = item.get_metadata().get("alt_text", "")
        if item.get_type() == "image":
            return f"![{alt_text}]({content})"
        return f"[{item.get_type()} file]({content})"

    def save_markdown(self, sequence, filename: Optional[str] = None) -> str:
        if filename is None:
            if sequence.id:
                filename = f"sequence_{sequence.id}.md"
            elif sequence.name:
                clean_name = "".join(c for c in sequence.name if c.isalnum() or c in (" ", "-", "_")).strip().replace(" ", "_")
                filename = f"{clean_name}.md"
            else:
                filename = f"sequence_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        if not filename.endswith(".md"):
            filename += ".md"
        file_path = self.mds_dir / filename
        file_path.write_text(self.sequence_to_markdown(sequence), encoding="utf-8")
        return str(file_path)

    def get_markdown_path(self, sequence) -> Optional[str]:
        if sequence.id:
            return str(self.mds_dir / f"sequence_{sequence.id}.md")
        if sequence.name:
            clean_name = "".join(c for c in sequence.name if c.isalnum() or c in (" ", "-", "_")).strip().replace(" ", "_")
            return str(self.mds_dir / f"{clean_name}.md")
        return None

    def delete_markdown(self, sequence) -> bool:
        file_path = self.get_markdown_path(sequence)
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
            return True
        return False


_renderer_instance: Optional[MarkdownRenderer] = None


def get_markdown_renderer() -> MarkdownRenderer:
    global _renderer_instance
    if _renderer_instance is None:
        _renderer_instance = MarkdownRenderer()
    return _renderer_instance

