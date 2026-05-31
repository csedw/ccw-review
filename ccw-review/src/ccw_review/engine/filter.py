"""File filtering: .gitignore-aware filtering, extension checks, binary detection."""

from pathlib import Path

import pathspec

from ..config.schema import FileFilterConfig


class FileFilter:
    """Filters discovered files based on config rules.

    Applies in order:
    1. Binary file detection
    2. File size check
    3. .gitignore pattern matching (if enabled)
    4. Extension exclusion/inclusion
    5. Glob pattern exclusion
    """

    def __init__(self, config: FileFilterConfig, project_root: str | Path):
        self.config = config
        self.project_root = Path(project_root)
        self._gitignore_spec: pathspec.PathSpec | None = None

        if config.respect_gitignore:
            self._load_gitignore()

    def filter(self, files: list[str]) -> list[str]:
        """Apply all filters to a list of file paths.

        Args:
            files: List of relative file paths.

        Returns:
            Filtered list of file paths that pass all rules.
        """
        result: list[str] = []
        for file_path in files:
            if self._should_include(file_path):
                result.append(file_path)
        return result

    def _should_include(self, file_path: str) -> bool:
        """Check if a single file should be included."""
        full_path = self.project_root / file_path

        # 1. File must exist
        if not full_path.is_file():
            return False

        # 2. Binary detection
        if self.config.exclude_binary and self._is_binary(full_path):
            return False

        # 3. File size
        try:
            size_kb = full_path.stat().st_size / 1024
            if size_kb > self.config.max_file_size_kb:
                return False
        except OSError:
            return False

        # 4. .gitignore matching
        if self._gitignore_spec and self._gitignore_spec.match_file(file_path):
            return False

        # 5. Glob pattern exclusion
        if self._matches_exclude_pattern(file_path):
            return False

        # 6. Extension exclusion (explicit excludes take priority)
        suffix = full_path.suffix.lower()
        if suffix in self.config.exclude_extensions:
            return False

        # 7. Extension inclusion (if include list is specified)
        if self.config.include_extensions:
            if suffix not in self.config.include_extensions:
                return False

        return True

    def _load_gitignore(self) -> None:
        """Load .gitignore file and compile patterns."""
        gitignore_path = self.project_root / ".gitignore"
        patterns: list[str] = []

        if gitignore_path.is_file():
            with open(gitignore_path, encoding="utf-8", errors="ignore") as f:
                patterns.extend(line.rstrip("\n") for line in f)

        # Always add common VCS patterns
        patterns.append(".git/")

        self._gitignore_spec = pathspec.PathSpec.from_lines(
            "gitignore", patterns
        )

    def _matches_exclude_pattern(self, file_path: str) -> bool:
        """Check if file matches any exclude glob pattern."""
        # Use pathspec for consistent gitignore-style matching
        if not self.config.exclude_patterns:
            return False

        spec = pathspec.PathSpec.from_lines("gitignore", self.config.exclude_patterns)
        return spec.match_file(file_path)

    @staticmethod
    def _is_binary(file_path: Path) -> bool:
        """Detect if a file is binary by checking for null bytes in the first 8KB."""
        try:
            with open(file_path, "rb") as f:
                chunk = f.read(8192)
                return b"\x00" in chunk
        except (OSError, PermissionError):
            return True
