"""Finding data model representing a single code issue."""

from dataclasses import dataclass, field

from .enums import Category, Severity


@dataclass
class Finding:
    """A single code review finding.

    Represents one issue discovered in code: a security vulnerability,
    logic error, performance problem, style deviation, or maintainability concern.
    """

    file: str
    """Relative file path where the issue was found."""

    severity: Severity
    """How severe the issue is (error, warning, info, suggestion)."""

    category: Category
    """What kind of issue (security, performance, logic, style, maintainability)."""

    title: str
    """Brief one-line summary of the finding."""

    description: str
    """Detailed explanation of the issue and why it matters."""

    suggestion: str
    """Actionable recommendation for fixing the issue."""

    line_start: int | None = None
    """Starting line number (1-indexed, inclusive)."""

    line_end: int | None = None
    """Ending line number (1-indexed, inclusive)."""

    code_snippet: str | None = None
    """Relevant code excerpt showing the issue."""

    rule_id: str | None = None
    """Optional reference to a config-defined rule that flagged this."""
