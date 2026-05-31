"""Token-aware file batching for API calls.

Uses a Best-Fit Decreasing greedy algorithm to pack files into batches
that stay within token budget limits.
"""

import logging
from pathlib import Path

from ..llm.token_counter import TokenCounter

logger = logging.getLogger(__name__)


class FileChunker:
    """Groups files into batches that fit within token limits.

    Strategy: Sort files by token count descending (largest first),
    then use a best-fit bin-packing algorithm to minimize the number
    of API calls while respecting token budget.
    """

    # Reserve tokens for system prompt, user instructions, and response
    OVERHEAD_RESERVE = 8000

    def __init__(
        self,
        max_tokens_per_call: int,
        token_counter: TokenCounter | None = None,
    ):
        """Initialize the chunker.

        Args:
            max_tokens_per_call: Maximum input tokens per API call (including system).
            token_counter: TokenCounter instance. Creates one if not provided.
        """
        self.max_tokens = max_tokens_per_call
        self.effective_max = max(0, max_tokens_per_call - self.OVERHEAD_RESERVE)
        self._token_counter = token_counter or TokenCounter()
        self.project_root: str = "."

    def set_project_root(self, root: str) -> None:
        """Set the project root for resolving relative paths."""
        self.project_root = root

    def chunk(
        self,
        files: list[str],
        changed_lines: dict[str, list[tuple[int, int]]] | None = None,
    ) -> list[list[str]]:
        """Chunk files into batches for API calls.

        Args:
            files: List of relative file paths.
            changed_lines: Optional per-file changed line ranges (for diff mode).

        Returns:
            List of batches, each batch is a list of file paths.
        """
        if not files:
            return []

        # Count tokens for each file
        file_entries: list[tuple[str, int]] = []
        oversized_files: list[str] = []

        for file_path in files:
            full_path = Path(self.project_root) / file_path
            try:
                token_count, _ = self._token_counter.count_file(str(full_path))
                if token_count > self.effective_max:
                    oversized_files.append(file_path)
                    logger.warning(
                        "File %s has %d tokens, exceeds max %d — will review alone or split",
                        file_path,
                        token_count,
                        self.effective_max,
                    )
                file_entries.append((file_path, token_count))
            except FileNotFoundError:
                logger.warning("File not found during chunking: %s", file_path)
                continue

        if not file_entries:
            return []

        # Sort by token count descending (best-fit decreasing)
        file_entries.sort(key=lambda x: x[1], reverse=True)

        # Bin-packing: each bin has remaining capacity
        batches: list[list[str]] = []
        remaining_caps: list[int] = []

        for file_path, token_count in file_entries:
            # Find the bin with the best fit (smallest remaining capacity that fits)
            best_idx = -1
            best_remaining = self.effective_max + 1

            for i, cap in enumerate(remaining_caps):
                if cap >= token_count and (cap - token_count) < best_remaining:
                    best_idx = i
                    best_remaining = cap - token_count

            if best_idx >= 0:
                # Add to existing batch
                batches[best_idx].append(file_path)
                remaining_caps[best_idx] -= token_count
            else:
                # Create new batch
                batches.append([file_path])
                remaining_caps.append(self.effective_max - token_count)

        logger.info(
            "Chunked %d files into %d batches (avg %.1f files/batch)",
            len(file_entries),
            len(batches),
            len(file_entries) / len(batches),
        )

        return batches
