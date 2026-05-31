"""Tests for file filtering."""

from ccw_review.config.schema import FileFilterConfig
from ccw_review.engine.filter import FileFilter


class TestFileFilter:
    """Tests for FileFilter."""

    def test_filter_respects_gitignore(self, temp_project):
        """Test that .gitignore patterns are respected."""
        config = FileFilterConfig(respect_gitignore=True)
        file_filter = FileFilter(config, str(temp_project))

        files = ["src/app.js", "node_modules/package/index.js", "src/bundle.min.js"]
        filtered = file_filter.filter(files)

        # node_modules should be filtered by .gitignore
        assert "node_modules/package/index.js" not in filtered
        assert "src/app.js" in filtered

    def test_filter_excludes_extensions(self, temp_project):
        """Test extension-based exclusion."""
        config = FileFilterConfig(
            respect_gitignore=False,
            exclude_extensions=[".min.js"],
        )
        file_filter = FileFilter(config, str(temp_project))

        files = ["src/app.js", "src/bundle.min.js"]
        filtered = file_filter.filter(files)

        assert "src/app.js" in filtered
        assert "src/bundle.min.js" not in filtered

    def test_filter_excludes_patterns(self, temp_project):
        """Test glob pattern exclusion."""
        config = FileFilterConfig(
            respect_gitignore=False,
            exclude_patterns=["*.log"],
        )
        file_filter = FileFilter(config, str(temp_project))

        # Create a log file
        (temp_project / "test.log").write_text("log content")

        files = ["src/app.js", "test.log"]
        filtered = file_filter.filter(files)

        assert "src/app.js" in filtered
        assert "test.log" not in filtered

    def test_filter_size_limit(self, temp_project):
        """Test max file size filtering."""
        # Create a large file
        large_file = temp_project / "src" / "large.js"
        large_file.write_text("x" * (300 * 1024))  # 300KB

        config = FileFilterConfig(
            respect_gitignore=False,
            max_file_size_kb=200,
        )
        file_filter = FileFilter(config, str(temp_project))

        files = ["src/app.js", "src/large.js"]
        filtered = file_filter.filter(files)

        assert "src/app.js" in filtered
        assert "src/large.js" not in filtered

    def test_binary_detection(self, temp_project):
        """Test binary file detection."""
        config = FileFilterConfig(respect_gitignore=False, exclude_binary=True)
        file_filter = FileFilter(config, str(temp_project))

        # Create a binary file
        bin_file = temp_project / "src" / "image.png"
        bin_file.write_bytes(b"\x89PNG\x00\x00\x00\rIHDR")

        files = ["src/app.js", "src/image.png"]
        filtered = file_filter.filter(files)

        assert "src/app.js" in filtered
        assert "src/image.png" not in filtered
