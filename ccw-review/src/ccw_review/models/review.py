"""Review result models aggregating findings across files."""

from dataclasses import dataclass, field
from time import time

from .finding import Finding


@dataclass
class FileReview:
    """Review results for a single file."""

    file_path: str
    """Relative path of the reviewed file."""

    sha256: str
    """SHA-256 hash of the file content at review time."""

    findings: list[Finding] = field(default_factory=list)
    """Issues found in this file."""

    token_usage: dict[str, int] = field(default_factory=dict)
    """Token usage: prompt_tokens, completion_tokens, cache_read_tokens, etc."""

    review_time_ms: float = 0.0
    """Time spent reviewing this file in milliseconds."""

    @property
    def finding_count(self) -> int:
        """Total number of findings in this file."""
        return len(self.findings)


@dataclass
class ReviewResult:
    """Aggregated results from a complete review run."""

    mode: str
    """Review mode: 'diff' or 'full'."""

    project_root: str
    """Absolute path to the project root."""

    files_reviewed: list[FileReview] = field(default_factory=list)
    """Per-file review results."""

    files_skipped: list[str] = field(default_factory=list)
    """Files that were skipped (filtered out, binary, too large)."""

    total_token_usage: dict[str, int] = field(default_factory=dict)
    """Aggregated token usage across all API calls."""

    elapsed_time_sec: float = 0.0
    """Total wall-clock time for the review."""

    _start_time: float = field(default_factory=time, repr=False)

    @property
    def total_findings(self) -> int:
        """Total number of findings across all files."""
        return sum(fr.finding_count for fr in self.files_reviewed)

    @property
    def summary_by_severity(self) -> dict[str, int]:
        """Count findings grouped by severity."""
        counts: dict[str, int] = {}
        for fr in self.files_reviewed:
            for f in fr.findings:
                counts[f.severity.value] = counts.get(f.severity.value, 0) + 1
        return counts

    @property
    def summary_by_category(self) -> dict[str, int]:
        """Count findings grouped by category."""
        counts: dict[str, int] = {}
        for fr in self.files_reviewed:
            for f in fr.findings:
                counts[f.category.value] = counts.get(f.category.value, 0) + 1
        return counts

    def finalize(self) -> None:
        """Mark review as complete and compute elapsed time."""
        self.elapsed_time_sec = time() - self._start_time
