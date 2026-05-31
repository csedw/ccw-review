"""SHA-256 based review result caching.

Caches review results keyed by file content hash to avoid re-reviewing
unchanged files within the TTL period.
"""

import hashlib
import json
import logging
import time
from pathlib import Path

from ..models.finding import Finding
from ..models.review import FileReview

logger = logging.getLogger(__name__)


class ReviewCache:
    """JSON-file-based cache for file review results.

    Keys are SHA-256 hashes of file content. Values include the findings
    and metadata. Entries expire after a configurable TTL.

    The cache file is a simple JSON object:
    {
        "entries": {
            "<sha256>": {
                "file_path": "...",
                "findings": [...],
                "cached_at": <unix_timestamp>,
                "token_usage": {...}
            }
        }
    }
    """

    def __init__(self, cache_path: str | Path, ttl_days: int = 7):
        """Initialize the cache.

        Args:
            cache_path: Path to the JSON cache file.
            ttl_days: Time-to-live for cache entries in days.
        """
        self._cache_path = Path(cache_path)
        self._ttl_seconds = ttl_days * 24 * 3600
        self._entries: dict[str, dict] = {}
        self._loaded = False

    @property
    def cache_path(self) -> Path:
        return self._cache_path

    def _ensure_loaded(self) -> None:
        """Load cache from disk if not already loaded."""
        if self._loaded:
            return

        if self._cache_path.is_file():
            try:
                with open(self._cache_path, encoding="utf-8") as f:
                    data = json.load(f)
                self._entries = data.get("entries", {})
                logger.debug(
                    "Loaded %d cache entries from %s",
                    len(self._entries),
                    self._cache_path,
                )
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("Failed to load cache file: %s", e)
                self._entries = {}

        self._loaded = True

    def get(self, file_path: str, sha256: str) -> FileReview | None:
        """Retrieve a cached review for a file.

        Args:
            file_path: The relative file path.
            sha256: SHA-256 hash of the file content.

        Returns:
            Cached FileReview if found and not expired, None otherwise.
        """
        self._ensure_loaded()

        entry = self._entries.get(sha256)
        if entry is None:
            return None

        # Check TTL
        cached_at = entry.get("cached_at", 0)
        age = time.time() - cached_at
        if age > self._ttl_seconds:
            logger.debug("Cache entry expired for %s (age: %.1f days)", file_path, age / 86400)
            return None

        # Validate that the file path matches
        if entry.get("file_path") != file_path:
            # Same content hash but different path — still valid (file was renamed/moved)
            logger.debug("Cache hit for %s (path changed from %s)", file_path, entry.get("file_path"))

        # Reconstruct findings
        findings = []
        for f_data in entry.get("findings", []):
            from ..models.enums import Category, Severity

            finding = Finding(
                file=f_data.get("file", file_path),
                severity=Severity(f_data.get("severity", "info")),
                category=Category(f_data.get("category", "maintainability")),
                title=f_data.get("title", ""),
                description=f_data.get("description", ""),
                suggestion=f_data.get("suggestion", ""),
                line_start=f_data.get("line_start"),
                line_end=f_data.get("line_end"),
                code_snippet=f_data.get("code_snippet"),
                rule_id=f_data.get("rule_id"),
            )
            findings.append(finding)

        review = FileReview(
            file_path=file_path,
            sha256=sha256,
            findings=findings,
            token_usage=entry.get("token_usage", {}),
            review_time_ms=entry.get("review_time_ms", 0),
        )

        logger.debug("Cache hit for %s (%d findings)", file_path, len(findings))
        return review

    def put(self, file_path: str, sha256: str, review: FileReview) -> None:
        """Store a review result in the cache.

        Args:
            file_path: The relative file path.
            sha256: SHA-256 hash of the file content.
            review: The FileReview to cache.
        """
        self._ensure_loaded()

        self._entries[sha256] = {
            "file_path": file_path,
            "findings": [
                {
                    "file": f.file,
                    "severity": f.severity.value,
                    "category": f.category.value,
                    "title": f.title,
                    "description": f.description,
                    "suggestion": f.suggestion,
                    "line_start": f.line_start,
                    "line_end": f.line_end,
                    "code_snippet": f.code_snippet,
                    "rule_id": f.rule_id,
                }
                for f in review.findings
            ],
            "token_usage": review.token_usage,
            "review_time_ms": review.review_time_ms,
            "cached_at": time.time(),
        }

        self._save()

    def invalidate(self, file_path: str | None = None) -> int:
        """Invalidate cache entries.

        Args:
            file_path: If provided, only invalidate entries for this file.
                      If None, invalidate all entries.

        Returns:
            Number of entries invalidated.
        """
        self._ensure_loaded()

        if file_path is None:
            count = len(self._entries)
            self._entries.clear()
            self._save()
            return count

        # Find and remove entries for specific file path
        keys_to_remove = [
            k for k, v in self._entries.items() if v.get("file_path") == file_path
        ]
        for key in keys_to_remove:
            del self._entries[key]

        self._save()
        return len(keys_to_remove)

    def cleanup_expired(self) -> int:
        """Remove expired cache entries.

        Returns:
            Number of entries removed.
        """
        self._ensure_loaded()

        now = time.time()
        expired = [
            k
            for k, v in self._entries.items()
            if now - v.get("cached_at", 0) > self._ttl_seconds
        ]

        for key in expired:
            del self._entries[key]

        if expired:
            self._save()
            logger.info("Cleaned up %d expired cache entries", len(expired))

        return len(expired)

    def size(self) -> int:
        """Get the number of cached entries."""
        self._ensure_loaded()
        return len(self._entries)

    def _save(self) -> None:
        """Persist cache to disk atomically."""
        try:
            # Write to temp file first, then rename for atomicity
            temp_path = self._cache_path.with_suffix(".tmp")
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump({"entries": self._entries}, f, indent=2, ensure_ascii=False)
            temp_path.replace(self._cache_path)
        except OSError as e:
            logger.warning("Failed to save cache: %s", e)


def compute_sha256(content: str) -> str:
    """Compute SHA-256 hash of a string.

    Args:
        content: The string content to hash.

    Returns:
        Hex-encoded SHA-256 digest.
    """
    return hashlib.sha256(content.encode("utf-8", errors="replace")).hexdigest()


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hash of a file's contents.

    Args:
        file_path: Path to the file.

    Returns:
        Hex-encoded SHA-256 digest.
    """
    sha = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(65536)  # 64KB chunks
            if not chunk:
                break
            sha.update(chunk)
    return sha.hexdigest()
