"""File discovery: scan directories and extract git diffs."""

from pathlib import Path


class FileDiscovery:
    """Discovers files to review from directories or git diffs.

    In 'full' mode, recursively walks a directory tree.
    In 'diff' mode, extracts changed files from git (handled by git/ module).
    """

    # Common source code extensions that are reviewable
    REVIEWABLE_EXTENSIONS: set[str] = {
        ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
        ".py", ".pyi", ".pyx",
        ".go",
        ".rs",
        ".java", ".kt", ".kts",
        ".c", ".cpp", ".cc", ".cxx", ".h", ".hpp",
        ".rb",
        ".php",
        ".swift",
        ".scala",
        ".cs",
        ".vue", ".svelte",
        ".sql",
        ".sh", ".bash", ".zsh",
        ".yaml", ".yml",
        ".toml",
        ".tf", ".hcl",
        ".dockerfile", "Dockerfile",
        ".html", ".css", ".scss", ".less",
        ".md", ".mdx",
    }

    def __init__(self, root_path: str | Path):
        self.root_path = Path(root_path).resolve()

    def discover_from_scan(
        self,
        path: str | Path | None = None,
        include_extensions: list[str] | None = None,
    ) -> list[str]:
        """Discover all reviewable files by scanning a directory tree.

        Args:
            path: Directory to scan. Defaults to the root_path.
            include_extensions: Optional list of extensions to include.
                               If empty, uses REVIEWABLE_EXTENSIONS.

        Returns:
            List of relative file paths.
        """
        scan_root = Path(path).resolve() if path else self.root_path
        exts = (
            set(include_extensions)
            if include_extensions
            else self.REVIEWABLE_EXTENSIONS
        )

        files: list[str] = []
        for item in scan_root.rglob("*"):
            if item.is_file():
                # Check if extension is reviewable (case-insensitive)
                suffix = item.suffix.lower()
                if suffix in exts or item.name in exts:
                    try:
                        rel_path = item.relative_to(self.root_path)
                        files.append(str(rel_path))
                    except ValueError:
                        # File is outside project root — use absolute path
                        files.append(str(item))

        return sorted(files)

    def discover_from_paths(self, file_paths: list[str]) -> list[str]:
        """Use an explicit list of file paths.

        Args:
            file_paths: List of file paths (relative or absolute).

        Returns:
            Resolved relative paths.
        """
        files: list[str] = []
        for fp in file_paths:
            p = Path(fp)
            if not p.is_absolute():
                p = self.root_path / p
            if p.is_file():
                try:
                    files.append(str(p.relative_to(self.root_path)))
                except ValueError:
                    files.append(str(p))
        return sorted(files)
