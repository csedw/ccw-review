"""Git diff extraction for targeted code review.

Extracts meaningful diff content and identifies changed line ranges
to enable focused, token-efficient reviews.
"""

import logging
import re
from pathlib import Path
from typing import Any

from ..config.schema import FileFilterConfig
from ..engine.filter import FileFilter
from .repo import GitRepo

logger = logging.getLogger(__name__)


class DiffExtractor:
    """Extracts and processes git diffs for review.

    Capabilities:
    - Get unified diff for human-readable context
    - Extract per-file diffs
    - Identify changed line ranges for targeted review
    - Filter out non-reviewable diffs (binary, generated, lockfiles)
    """

    # Patterns for files that shouldn't be reviewed in diff mode
    NON_REVIEWABLE_PATTERNS = [
        r"\.lock$",
        r"package-lock\.json$",
        r"yarn\.lock$",
        r"pnpm-lock\.yaml$",
        r"\.min\.js$",
        r"\.min\.css$",
        r"\.map$",
        r"\.generated\.",
        r"\.d\.ts$",
        r"\.pb\.go$",
        r"poetry\.lock$",
        r"Pipfile\.lock$",
        r"\.svg$",
        r"\.png$",
        r"\.jpg$",
        r"\.jpeg$",
        r"\.gif$",
        r"\.ico$",
        r"\.woff2?$",
        r"\.ttf$",
        r"\.eot$",
    ]

    def __init__(
        self,
        repo: GitRepo,
        file_filter_config: FileFilterConfig | None = None,
    ):
        """Initialize the diff extractor.

        Args:
            repo: GitRepo instance.
            file_filter_config: Optional file filter config for additional filtering.
        """
        self._repo = repo
        self._filter_config = file_filter_config or FileFilterConfig()
        self._file_filter = FileFilter(
            self._filter_config, str(repo.working_dir)
        )

    def get_file_diffs(
        self,
        target: str = "HEAD~1",
        context_lines: int = 3,
    ) -> dict[str, str]:
        """Get per-file unified diffs.

        Args:
            target: Git reference to diff against.
            context_lines: Number of context lines in the unified diff.

        Returns:
            Dict mapping file path to its unified diff text.
        """
        raw_diff = self.get_unified_diff(target, context_lines)
        return self._split_diff_by_file(raw_diff)

    def get_unified_diff(
        self,
        target: str = "HEAD~1",
        context_lines: int = 3,
    ) -> str:
        """Get the full unified diff as text.

        Args:
            target: Git reference to diff against.
            context_lines: Number of context lines.

        Returns:
            Unified diff text.
        """
        try:
            diff_text = self._repo.repo.git.diff(
                target,
                unified=context_lines,
                # Exclude binary files
                no_textconv=True,
            )
            return diff_text
        except Exception as e:
            logger.error("Failed to get diff: %s", e)
            return ""

    def get_changed_regions(
        self,
        target: str = "HEAD~1",
    ) -> dict[str, list[tuple[int, int]]]:
        """Identify changed line ranges for each file.

        Returns a dict mapping file path to list of (start_line, end_line) tuples.
        These regions can be used to:
        1. Highlight which lines Claude should focus on
        2. Add line annotations to the review prompt
        3. Prioritize review of actually-changed code

        Args:
            target: Git reference to diff against.

        Returns:
            Dict of {file_path: [(start, end), ...]}.
        """
        diffs = self.get_file_diffs(target)
        regions: dict[str, list[tuple[int, int]]] = {}

        for file_path, diff_text in diffs.items():
            ranges = self._parse_hunk_ranges(diff_text)
            if ranges:
                regions[file_path] = ranges

        return regions

    def filter_reviewable_diffs(
        self,
        target: str = "HEAD~1",
    ) -> dict[str, str]:
        """Get diffs only for reviewable files.

        Filters out binary files, generated files, lockfiles, etc.

        Args:
            target: Git reference to diff against.

        Returns:
            Dict of {file_path: diff_text} for reviewable files only.
        """
        all_diffs = self.get_file_diffs(target)
        reviewable: dict[str, str] = {}

        for file_path, diff_text in all_diffs.items():
            if self._is_reviewable(file_path):
                reviewable[file_path] = diff_text

        return reviewable

    def get_reviewable_files(self, target: str = "HEAD~1") -> list[str]:
        """Get list of reviewable changed files.

        Args:
            target: Git reference to diff against.

        Returns:
            Sorted list of reviewable file paths.
        """
        changed_files = self._repo.get_diff_files(target)
        reviewable = [
            f for f in changed_files if self._is_reviewable(f)
        ]
        return sorted(reviewable)

    def _is_reviewable(self, file_path: str) -> bool:
        """Check if a file is suitable for code review.

        Excludes binary files, generated code, minified bundles, lockfiles, etc.

        Args:
            file_path: Relative file path.

        Returns:
            True if the file should be reviewed.
        """
        # Check against non-reviewable patterns
        for pattern in self.NON_REVIEWABLE_PATTERNS:
            if re.search(pattern, file_path):
                return False

        # Check if file exists and isn't binary
        abs_path = self._repo.resolve_path(file_path)
        if not abs_path.is_file():
            # File was deleted — skip
            return False

        if FileFilter._is_binary(abs_path):
            return False

        return True

    @staticmethod
    def _split_diff_by_file(diff_text: str) -> dict[str, str]:
        """Split a unified diff into per-file dict.

        Parses the standard git diff format:
            diff --git a/path b/path
            ... (headers)
            @@ ... @@
            ... (hunks)

        Args:
            diff_text: Full unified diff text.

        Returns:
            Dict of {file_path: diff_text}.
        """
        if not diff_text.strip():
            return {}

        per_file: dict[str, str] = {}
        current_file: str | None = None
        current_lines: list[str] = []

        # Pattern to detect new file in diff: diff --git a/<path> b/<path>
        file_pattern = re.compile(r"^diff --git a/(.+?) b/(.+?)$")

        for line in diff_text.split("\n"):
            match = file_pattern.match(line)
            if match:
                # Save previous file
                if current_file and current_lines:
                    per_file[current_file] = "\n".join(current_lines)

                # Start new file
                current_file = match.group(2)  # b/ path (new version)
                current_lines = [line]
            elif current_file:
                current_lines.append(line)

        # Save last file
        if current_file and current_lines:
            per_file[current_file] = "\n".join(current_lines)

        return per_file

    @staticmethod
    def _parse_hunk_ranges(diff_text: str) -> list[tuple[int, int]]:
        """Parse hunk headers to extract changed line ranges.

        Hunk headers look like: @@ -old_start,old_count +new_start,new_count @@
        We extract the 'new' line ranges (lines in the new version).

        Args:
            diff_text: Unified diff text for a single file.

        Returns:
            List of (start, end) line number tuples (1-indexed, inclusive).
        """
        # Match hunk headers: @@ -a,b +c,d @@
        hunk_pattern = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")

        ranges: list[tuple[int, int]] = []
        for line in diff_text.split("\n"):
            match = hunk_pattern.match(line)
            if match:
                start = int(match.group(1))
                count = int(match.group(2)) if match.group(2) else 1
                end = start + count - 1
                ranges.append((start, end))

        # Merge overlapping or adjacent ranges
        if not ranges:
            return []

        ranges.sort()
        merged = [ranges[0]]
        for r in ranges[1:]:
            last = merged[-1]
            if r[0] <= last[1] + 1:  # Overlapping or adjacent
                merged[-1] = (last[0], max(last[1], r[1]))
            else:
                merged.append(r)

        return merged
