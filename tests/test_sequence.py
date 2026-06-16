import tempfile
import unittest
import gc
import os
from pathlib import Path
from unittest.mock import patch

import multimodal_sequence.database as database_module
import multimodal_sequence.markdown_renderer as renderer_module
import multimodal_sequence.sequence as sequence_module
from multimodal_sequence import Image, MultimodalDatabase, MultimodalSequence, Text
from multimodal_sequence.markdown_renderer import MarkdownRenderer


class SequenceTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()

        self.db_path = str(Path(self.tmpdir.name) / "test.db")
        self.mds_dir = str(Path(self.tmpdir.name) / "mds")

        database_module._db_instance = MultimodalDatabase(self.db_path)
        renderer_module._renderer_instance = MarkdownRenderer(self.mds_dir)
        sequence_module.logger = sequence_module.get_logger()

    def tearDown(self):
        self._reset_singletons()
        gc.collect()
        try:
            os.remove(self.db_path)
        except FileNotFoundError:
            pass
        self.tmpdir.cleanup()

    def _reset_singletons(self):
        database_module._db_instance = None
        renderer_module._renderer_instance = None

    def test_save_load_and_markdown(self):
        image_path = Path(self.tmpdir.name) / "image.png"
        image_path.write_bytes(b"png")

        with patch("multimodal_sequence.sequence.url_accessible", return_value=True):
            seq = MultimodalSequence(
                Text("hello"),
                Image(str(image_path), alt_text="demo"),
                name="sample",
                description="demo sequence",
                auto_save=False,
            )

            self.assertTrue(seq.validate())
            seq_id = seq.save()
            self.assertIsNotNone(seq_id)
            self.assertEqual(len(seq), 2)

            loaded = MultimodalSequence.load(seq_id)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.name, "sample")
            self.assertEqual(len(loaded), 2)
            self.assertEqual(loaded.get_text_content(), "hello")

            md = loaded.to_markdown()
            self.assertIn("# sample", md)
            self.assertIn("hello", md)

            saved_md = loaded.save_markdown("sample")
            self.assertTrue(Path(saved_md).exists())

    def test_textualize_and_multimodalize(self):
        image_path = Path(self.tmpdir.name) / "image.png"
        image_path.write_bytes(b"png")

        with patch("multimodal_sequence.sequence.url_accessible", return_value=True):
            seq = MultimodalSequence(Text("before"), Image(str(image_path)), Text("after"), auto_save=False)
            seq.save()

            textualized = seq.textualize()
            self.assertIn("<image:", textualized.get_text_content())

            restored = textualized.multimodalize()
            self.assertGreaterEqual(len(restored.get_items_by_type("image")), 1)

    def test_concat_sequences_and_listing(self):
        a = MultimodalSequence(Text("a"), auto_save=False)
        b = MultimodalSequence(Text("b"), auto_save=False)
        a.save()
        b.save()

        merged = MultimodalSequence.concat_sequences(a, b, auto_save=False)
        self.assertEqual(merged.get_text_content(), "a b")
        self.assertEqual(merged.metadata["total_source_sequences"], 2)

        listed = MultimodalSequence.list_all()
        self.assertGreaterEqual(len(listed), 2)


if __name__ == "__main__":
    unittest.main()
