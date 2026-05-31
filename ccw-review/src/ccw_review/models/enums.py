"""Enumerations for review severity and category."""

from enum import StrEnum


class Severity(StrEnum):
    """Severity level of a review finding."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    SUGGESTION = "suggestion"

    @property
    def weight(self) -> int:
        """Numeric weight for sorting (higher = more severe)."""
        return {
            Severity.ERROR: 4,
            Severity.WARNING: 3,
            Severity.INFO: 2,
            Severity.SUGGESTION: 1,
        }[self]

    @property
    def icon(self) -> str:
        """Unicode icon for terminal display."""
        return {
            Severity.ERROR: "🔴",
            Severity.WARNING: "🟡",
            Severity.INFO: "🔵",
            Severity.SUGGESTION: "⚪",
        }[self]


class Category(StrEnum):
    """Category of a review finding."""

    SECURITY = "security"
    PERFORMANCE = "performance"
    LOGIC = "logic"
    STYLE = "style"
    MAINTAINABILITY = "maintainability"
