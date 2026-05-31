"""Token counting using tiktoken (cl100k_base, close to Claude's tokenizer)."""

from pathlib import Path

import tiktoken


class TokenCounter:
    """Estimates token counts for code files.

    Uses OpenAI's cl100k_base encoding, which is a close approximation
    to Anthropic Claude's tokenizer (typically within 5-10%).
    """

    def __init__(self, model_encoding: str = "cl100k_base"):
        """Initialize the token counter.

        Args:
            model_encoding: The tiktoken encoding name. cl100k_base is closest to Claude.
        """
        self._encoding = tiktoken.get_encoding(model_encoding)

    def count(self, text: str) -> int:
        """Count tokens in a text string.

        Args:
            text: The text to count tokens for.

        Returns:
            Estimated token count.
        """
        return len(self._encoding.encode(text))

    def count_file(self, path: str | Path) -> tuple[int, str]:
        """Count tokens in a file.

        Args:
            path: Path to the file.

        Returns:
            Tuple of (token_count, file_content).
        """
        file_path = Path(path)
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except (OSError, PermissionError) as e:
            raise FileNotFoundError(f"Cannot read file {path}: {e}")

        token_count = self.count(content)
        return token_count, content

    def count_files(self, paths: list[str]) -> list[tuple[str, int, str]]:
        """Count tokens for multiple files.

        Args:
            paths: List of file paths.

        Returns:
            List of tuples (file_path, token_count, file_content).
        """
        results: list[tuple[str, int, str]] = []
        for path in paths:
            try:
                count, content = self.count_file(path)
                results.append((path, count, content))
            except FileNotFoundError:
                continue
        return results

    def estimate_system_prompt_tokens(self, system_prompt: str) -> int:
        """Estimate token count for a system prompt.

        Args:
            system_prompt: The system prompt text.

        Returns:
            Estimated token count.
        """
        return self.count(system_prompt)
