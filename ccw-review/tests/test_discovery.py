"""Tests for file discovery."""

from ccw_review.engine.discovery import FileDiscovery


class TestFileDiscovery:
    """Tests for FileDiscovery."""

    def test_discover_from_scan(self, temp_project):
        """Test discovering files from a directory scan."""
        discovery = FileDiscovery(str(temp_project))
        files = discovery.discover_from_scan()

        file_names = [f.replace("\\", "/") for f in files]
        assert any("app.js" in f for f in file_names)
        assert any("utils.py" in f for f in file_names)

    def test_discover_with_include_extensions(self, temp_project):
        """Test filtering by extensions during discovery."""
        discovery = FileDiscovery(str(temp_project))
        files = discovery.discover_from_scan(include_extensions=[".py"])

        assert all(f.endswith(".py") for f in files)
        assert len(files) > 0

    def test_discover_from_paths(self, temp_project):
        """Test using explicit file paths."""
        discovery = FileDiscovery(str(temp_project))
        js_file = temp_project / "src" / "app.js"
        files = discovery.discover_from_paths([str(js_file)])

        assert len(files) == 1
        assert "app.js" in files[0]

    def test_reviewable_extensions(self):
        """Test that REVIEWABLE_EXTENSIONS contains common extensions."""
        assert ".js" in FileDiscovery.REVIEWABLE_EXTENSIONS
        assert ".py" in FileDiscovery.REVIEWABLE_EXTENSIONS
        assert ".go" in FileDiscovery.REVIEWABLE_EXTENSIONS
        assert ".ts" in FileDiscovery.REVIEWABLE_EXTENSIONS
