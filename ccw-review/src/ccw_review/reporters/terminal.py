"""Rich-powered terminal reporter with color-coded output."""

from pathlib import Path

from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from ..models.review import ReviewResult
from .base import BaseReporter


class TerminalReporter(BaseReporter):
    """Generates color-coded terminal output using Rich.

    Features:
    - Summary statistics with color-coded severity badges
    - Per-file findings with syntax-highlighted code snippets
    - Severity distribution table
    - Category distribution table
    """

    SEVERITY_COLORS = {
        "error": "red",
        "warning": "yellow",
        "info": "blue",
        "suggestion": "dim",
    }

    SEVERITY_ICONS = {
        "error": "[E]",
        "warning": "[W]",
        "info": "[I]",
        "suggestion": "[S]",
    }

    SEVERITY_LABELS = {
        "error": "ERROR",
        "warning": "WARN",
        "info": "INFO",
        "suggestion": "SUGG",
    }

    def __init__(self, output_dir: str | Path = "./ccw-review-output"):
        super().__init__(output_dir)
        self.console = Console()

    def generate(self, result: ReviewResult) -> str:
        """Generate terminal output (returns empty string — uses console directly).

        Args:
            result: The complete review result.

        Returns:
            Empty string (terminal output is rendered directly).
        """
        self._render(result)
        return ""

    def write(self, result: ReviewResult, filename: str | None = None) -> Path:
        """Not applicable for terminal — renders to console."""
        self._render(result)
        return Path("/dev/null")

    def _render(self, result: ReviewResult) -> None:
        """Render the full terminal report."""
        self._render_summary(result)
        if result.total_findings > 0:
            self._render_severity_table(result)
            self._render_category_table(result)
            self._render_findings(result)
        else:
            self.console.print("\n[green]✓ No issues found![/]")

    def _render_summary(self, result: ReviewResult) -> None:
        """Render the summary panel."""
        summary_text = (
            f"Files reviewed: {len(result.files_reviewed)}\n"
            f"Findings: {result.total_findings}\n"
            f"Time: {result.elapsed_time_sec:.1f}s"
        )
        if result.total_token_usage:
            tok = result.total_token_usage
            summary_text += (
                f"\nTokens: {tok.get('input_tokens', 0):,} in / "
                f"{tok.get('output_tokens', 0):,} out"
            )
            if tok.get("cache_read_tokens", 0) > 0:
                summary_text += f"\nCache saved: {tok['cache_read_tokens']:,} tokens"

        self.console.print(
            Panel(summary_text, title="Code Review", border_style="cyan")
        )

    def _render_severity_table(self, result: ReviewResult) -> None:
        """Render findings grouped by severity."""
        table = Table(title="Findings by Severity")
        table.add_column("Severity", style="bold")
        table.add_column("Count", justify="right")
        table.add_column("Bar", justify="left")

        max_count = max(result.summary_by_severity.values()) if result.summary_by_severity else 1

        for sev in ["error", "warning", "info", "suggestion"]:
            count = result.summary_by_severity.get(sev, 0)
            if count > 0:
                color = self.SEVERITY_COLORS[sev]
                icon = self.SEVERITY_ICONS[sev]
                bar_width = max(1, int(count / max_count * 30))
                bar = "█" * bar_width
                table.add_row(
                    f"{icon} [{color}]{sev.upper()}[/]",
                    str(count),
                    f"[{color}]{bar}[/]",
                )

        self.console.print(table)

    def _render_category_table(self, result: ReviewResult) -> None:
        """Render findings grouped by category."""
        table = Table(title="Findings by Category")
        table.add_column("Category", style="bold")
        table.add_column("Count", justify="right")

        for cat, count in sorted(
            result.summary_by_category.items(), key=lambda x: -x[1]
        ):
            if count > 0:
                table.add_row(cat.capitalize(), str(count))

        self.console.print(table)

    def _render_findings(self, result: ReviewResult) -> None:
        """Render per-file findings."""
        self.console.print("\n[bold underline]Findings:[/]")

        for file_review in result.files_reviewed:
            if not file_review.findings:
                continue

            self.console.print(
                f"\n[bold cyan]>> {file_review.file_path}[/]"
            )

            for finding in sorted(
                file_review.findings, key=lambda f: -f.severity.weight
            ):
                self._render_single_finding(finding)

    def _render_single_finding(self, finding) -> None:
        """Render a single finding."""
        from ..models.finding import Finding

        sev = finding.severity.value
        color = self.SEVERITY_COLORS.get(sev, "white")
        icon = self.SEVERITY_ICONS.get(sev, "")

        # First line: severity badge + title + category
        line_info = ""
        if finding.line_start:
            line_info = f" [dim](L{finding.line_start}"
            if finding.line_end and finding.line_end != finding.line_start:
                line_info += f"-L{finding.line_end}"
            line_info += ")[/]"

        self.console.print(
            f"  {icon} [{color}]{sev.upper()}[/] "
            f"[{color}]{finding.title}[/]"
            f"{line_info} "
            f"[dim italic]{finding.category.value}[/]"
        )

        # Description
        if finding.description:
            # Show first 250 chars
            desc = finding.description[:250]
            if len(finding.description) > 250:
                desc += "..."
            self.console.print(f"     {desc}")

        # Suggestion
        if finding.suggestion:
            self.console.print(f"     [green]Fix:[/] {finding.suggestion[:200]}")

        # Code snippet
        if finding.code_snippet:
            self.console.print("     [dim]Code:[/]")
            # Try to detect language for syntax highlighting
            lang = self._detect_language(finding.file)
            syntax = Syntax(
                finding.code_snippet,
                lang,
                theme="monokai",
                line_numbers=True,
                start_line=finding.line_start or 1,
            )
            self.console.print(syntax)

        self.console.print("")  # Blank line between findings

    @staticmethod
    def _detect_language(file_path: str) -> str:
        """Detect Pygments lexer name from file extension."""
        ext_map = {
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".py": "python",
            ".pyi": "python",
            ".go": "go",
            ".rs": "rust",
            ".java": "java",
            ".kt": "kotlin",
            ".rb": "ruby",
            ".php": "php",
            ".c": "c",
            ".cpp": "cpp",
            ".h": "c",
            ".hpp": "cpp",
            ".cs": "csharp",
            ".swift": "swift",
            ".sql": "sql",
            ".sh": "bash",
            ".bash": "bash",
            ".yaml": "yaml",
            ".yml": "yaml",
            ".toml": "toml",
            ".html": "html",
            ".css": "css",
            ".scss": "scss",
            ".vue": "html",
            ".svelte": "html",
        }
        ext = Path(file_path).suffix.lower()
        return ext_map.get(ext, "text")
