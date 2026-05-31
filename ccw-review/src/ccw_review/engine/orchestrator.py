"""Top-level review pipeline orchestrator.

Wires together: discovery → filter → chunk → cache-check → LLM review → parse → aggregate.
"""

import asyncio
import logging
import time
from pathlib import Path
from typing import Any

from ..config.schema import ProjectConfig
from ..llm.client import AnthropicClient
from ..llm.prompts import PathExtractor, build_system_prompt
from ..llm.token_counter import TokenCounter
from ..models.review import FileReview, ReviewResult
from .cache import ReviewCache, compute_file_sha256
from .chunker import FileChunker
from .discovery import FileDiscovery
from .filter import FileFilter

logger = logging.getLogger(__name__)


class ReviewOrchestrator:
    """Orchestrates the full code review pipeline.

    Supports two modes:
    - 'full': Scan entire project directory
    - 'diff': Review changes from git diff

    The pipeline is:
    1. Discover files (scan directory or git diff)
    2. Filter files (respect .gitignore, extensions, size)
    3. Chunk into token-budget-aware batches
    4. For each file in each batch:
       a. Check cache (SHA-256 of content)
       b. If miss: send to Claude API
       c. Parse response into Findings
       d. Update cache
    5. Aggregate results into ReviewResult
    """

    def __init__(
        self,
        config: ProjectConfig,
        api_key: str | None = None,
    ):
        """Initialize the orchestrator.

        Args:
            config: Full project configuration.
            api_key: Anthropic API key (optional, uses env var if not set).
        """
        self.config = config
        self.api_key = api_key or config.llm.api_key
        self.project_root = Path(config.path).resolve()
        self._client = AnthropicClient(config.llm, api_key=self.api_key)
        self._token_counter = TokenCounter()
        self._chunker = FileChunker(
            max_tokens_per_call=config.llm.max_file_tokens,
            token_counter=self._token_counter,
        )
        self._cache = ReviewCache(
            cache_path=self.project_root / config.cache.store_path,
            ttl_days=config.cache.ttl_days,
        )
        self._discovery = FileDiscovery(str(self.project_root))

        # Clean expired cache entries on init
        self._cache.cleanup_expired()

    async def run_full_scan(
        self,
        scan_path: str | None = None,
        progress_callback: Any = None,
    ) -> ReviewResult:
        """Run a full project scan.

        Args:
            scan_path: Optional subdirectory to scan. Defaults to project root.
            progress_callback: Optional async callback(done, total) for progress.

        Returns:
            ReviewResult with all findings aggregated.
        """
        result = ReviewResult(
            mode="full",
            project_root=str(self.project_root),
        )

        # Step 1: Discover files
        logger.info("Discovering files in %s...", scan_path or self.project_root)
        files = self._discovery.discover_from_scan(
            scan_path, self.config.file_filter.include_extensions
        )
        logger.info("Discovered %d files", len(files))

        # Step 2: Filter files
        file_filter = FileFilter(self.config.file_filter, str(self.project_root))
        filtered = file_filter.filter(files)
        result.files_skipped = [f for f in files if f not in filtered]
        logger.info(
            "Filtered to %d files (%d skipped)",
            len(filtered),
            len(result.files_skipped),
        )

        if not filtered:
            logger.info("No files to review after filtering")
            result.finalize()
            return result

        # Step 3: Chunk files
        self._chunker.set_project_root(str(self.project_root))
        batches = self._chunker.chunk(filtered)
        logger.info("Chunked into %d batches", len(batches))

        # Step 4: Review each batch
        await self._review_batches(batches, result, progress_callback)

        # Step 5: Finalize
        result.finalize()
        logger.info(
            "Review complete: %d findings in %d files (%.1fs)",
            result.total_findings,
            len(result.files_reviewed),
            result.elapsed_time_sec,
        )

        return result

    async def _review_batches(
        self,
        batches: list[list[str]],
        result: ReviewResult,
        progress_callback: Any = None,
    ) -> None:
        """Review multiple batches concurrently.

        Args:
            batches: List of file path batches.
            result: The ReviewResult to populate.
            progress_callback: Optional progress callback.
        """
        total_files = sum(len(b) for b in batches)
        completed = 0

        # Process batches with concurrency control
        sem = asyncio.Semaphore(self.config.llm.max_concurrency)

        async def process_batch(batch: list[str]) -> list[FileReview]:
            nonlocal completed
            async with sem:
                reviews = await self._review_single_batch(batch)
                completed += len(batch)
                if progress_callback:
                    await progress_callback(completed, total_files)
                return reviews

        # Run all batches concurrently (limited by semaphore)
        tasks = [process_batch(b) for b in batches]
        batch_results = await asyncio.gather(*tasks)

        for reviews in batch_results:
            result.files_reviewed.extend(reviews)

    async def _review_single_batch(self, batch: list[str]) -> list[FileReview]:
        """Review a single batch of files.

        For each file: check cache, if miss then send all files in batch
        to Claude together (for context), then parse per-file findings.

        Args:
            batch: List of file paths in this batch.

        Returns:
            List of FileReview objects for each file in the batch.
        """
        # Collect file contents and check cache
        file_data: list[dict[str, str]] = []
        cached_reviews: dict[str, FileReview] = {}
        uncached_files: list[str] = []

        for file_path in batch:
            full_path = self.project_root / file_path
            try:
                content = full_path.read_text(encoding="utf-8", errors="replace")
            except (OSError, PermissionError):
                logger.warning("Cannot read file: %s", file_path)
                continue

            sha256 = compute_file_sha256(full_path)

            # Check cache
            if self.config.cache.enabled:
                cached = self._cache.get(file_path, sha256)
                if cached:
                    cached_reviews[file_path] = cached
                    continue

            file_data.append({"path": file_path, "content": content})
            uncached_files.append(file_path)

        # If all files are cached, return cached results
        if not file_data:
            logger.debug("All %d files cached", len(cached_reviews))
            return list(cached_reviews.values())

        # Build system prompt with language hints
        language_hints = PathExtractor.get_language_hints(
            [f["path"] for f in file_data]
        )
        system_prompt = build_system_prompt(
            categories=self.config.review.categories,
            language_hints=language_hints,
        )

        # Send to Claude
        logger.info(
            "Reviewing batch: %d files (%d cached, %d fresh)",
            len(batch),
            len(cached_reviews),
            len(file_data),
        )

        try:
            findings, token_usage = await self._client.review_code(
                system_prompt=system_prompt,
                files=file_data,
                use_thinking=self.config.llm.thinking_budget > 0,
            )
        except Exception as e:
            logger.error("LLM review failed for batch: %s", e)
            # Return cached results if available, empty reviews for uncached
            results = list(cached_reviews.values())
            for f in uncached_files:
                results.append(FileReview(file_path=f, sha256="", findings=[]))
            return results

        # Distribute findings to files
        file_findings: dict[str, list] = {f: [] for f in uncached_files}
        for finding in findings:
            # Try to match finding to the correct file
            matched_file = self._match_finding_to_file(finding.file, uncached_files)
            if matched_file:
                finding.file = matched_file  # Normalize path
                file_findings[matched_file].append(finding)

        # Build FileReview objects for uncached files and cache them
        reviews: list[FileReview] = []
        for file_path in uncached_files:
            full_path = self.project_root / file_path
            try:
                sha256 = compute_file_sha256(full_path)
            except (OSError, PermissionError):
                sha256 = ""

            review = FileReview(
                file_path=file_path,
                sha256=sha256,
                findings=file_findings.get(file_path, []),
                token_usage=token_usage,
            )

            # Cache result
            if self.config.cache.enabled and sha256:
                self._cache.put(file_path, sha256, review)

            reviews.append(review)

        # Combine with cached reviews
        reviews.extend(cached_reviews.values())
        return reviews

    @staticmethod
    def _match_finding_to_file(
        finding_file: str,
        batch_files: list[str],
    ) -> str | None:
        """Match a finding's file path to one of the files in the batch.

        Handles cases where Claude returns partial or absolute paths.

        Args:
            finding_file: File path from the finding.
            batch_files: Files in the current batch.

        Returns:
            Matched file path, or None if no match.
        """
        # Exact match
        if finding_file in batch_files:
            return finding_file

        # Match by basename
        finding_basename = finding_file.replace("\\", "/").split("/")[-1]
        for bf in batch_files:
            bf_basename = bf.replace("\\", "/").split("/")[-1]
            if finding_basename == bf_basename:
                return bf

        # Match by suffix (partial path)
        for bf in batch_files:
            if bf.endswith(finding_file) or finding_file.endswith(bf.replace("\\", "/")):
                return bf

        return None
