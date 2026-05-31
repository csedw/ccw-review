"""Abstract base class for all reporters."""

from abc import ABC, abstractmethod
from pathlib import Path

from ..models.review import ReviewResult


class BaseReporter(ABC):
    """Abstract reporter interface.

    Each reporter implementation generates output in a specific format
    (terminal, HTML, JSON, Markdown) from a ReviewResult.
    """

    def __init__(self, output_dir: str | Path = "./ccw-review-output"):
        self.output_dir = Path(output_dir)

    @abstractmethod
    def generate(self, result: ReviewResult) -> str:
        """Generate the report content as a string.

        Args:
            result: The complete review result.

        Returns:
            The formatted report content.
        """
        ...

    @abstractmethod
    def write(self, result: ReviewResult, filename: str | None = None) -> Path:
        """Write the report to a file.

        Args:
            result: The complete review result.
            filename: Optional specific filename. If None, uses a default.

        Returns:
            Path to the written file.
        """
        ...
