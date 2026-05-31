"""Tests for file chunking."""

from ccw_review.engine.chunker import FileChunker
from ccw_review.llm.token_counter import TokenCounter


class TestFileChunker:
    """Tests for FileChunker."""

    def test_empty_files(self):
        """Test chunking with no files."""
        chunker = FileChunker(max_tokens_per_call=100000)
        batches = chunker.chunk([])
        assert batches == []

    def test_single_file(self, temp_project):
        """Test chunking a single file."""
        chunker = FileChunker(max_tokens_per_call=150000)
        chunker.set_project_root(str(temp_project))

        batches = chunker.chunk(["src/app.js"])
        assert len(batches) == 1
        assert len(batches[0]) == 1
        assert batches[0][0] == "src/app.js"

    def test_effective_max_calculation(self):
        """Test that effective max subtracts overhead."""
        chunker = FileChunker(max_tokens_per_call=150000)
        assert chunker.effective_max == 142000  # 150000 - 8000 overhead

    def test_multiple_files_same_batch(self, temp_project):
        """Test that small files are batched together."""
        chunker = FileChunker(max_tokens_per_call=150000)
        chunker.set_project_root(str(temp_project))

        files = ["src/app.js", "src/utils.py"]
        batches = chunker.chunk(files)

        # Both files should be in the same batch (they're small)
        assert len(batches) == 1
        assert len(batches[0]) == 2

    def test_nonexistent_file(self, temp_project):
        """Test that nonexistent files are gracefully handled."""
        chunker = FileChunker(max_tokens_per_call=150000)
        chunker.set_project_root(str(temp_project))

        batches = chunker.chunk(["src/nonexistent.js", "src/app.js"])
        # nonexistent file should be skipped, only real file remains
        assert len(batches) == 1
        assert "src/nonexistent.js" not in batches[0]
        assert "src/app.js" in batches[0]
