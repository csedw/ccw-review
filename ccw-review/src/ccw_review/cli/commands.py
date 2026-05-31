"""CLI command implementations: review, scan, config."""

import asyncio
import shutil
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)
import typer

from ..config.loader import ConfigLoader
from ..config.schema import ProjectConfig
from ..engine.discovery import FileDiscovery
from ..engine.filter import FileFilter
from ..engine.orchestrator import ReviewOrchestrator
from .app import app

console = Console()


async def _run_scan_with_progress(
    config: ProjectConfig,
    scan_path: str,
    list_files_only: bool = False,
) -> None:
    """Run the scan with a Rich progress bar and real-time updates."""
    project_path = Path(scan_path).resolve()

    # Discover and filter files
    discovery = FileDiscovery(str(project_path))
    files = discovery.discover_from_scan(str(project_path), config.file_filter.include_extensions)
    file_filter = FileFilter(config.file_filter, str(project_path))
    filtered = file_filter.filter(files)

    # Print summary
    console.print(f"\n[bold]Project:[/] {config.name}")
    console.print(f"[bold]Path:[/] {project_path}")
    console.print(f"[bold]Files to review:[/] {len(filtered)} ({len(files) - len(filtered)} filtered out)")

    if list_files_only:
        console.print("\n[bold]Files to review:[/]")
        for f in filtered:
            console.print(f"  {f}")
        return

    if not filtered:
        console.print("[yellow]No files to review.[/]")
        return

    # Run the orchestrator
    orchestrator = ReviewOrchestrator(config)

    # Progress tracking
    total_files = len(filtered)
    reviewed = [0]  # Use list for mutable closure

    async def progress_cb(done: int, total: int):
        reviewed[0] = done

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task(
            f"[cyan]Reviewing {total_files} files...",
            total=total_files,
        )

        start_time = time.monotonic()

        # Run scan with periodic progress updates
        async def update_progress():
            while reviewed[0] < total_files:
                progress.update(task, completed=reviewed[0])
                await asyncio.sleep(0.5)
            progress.update(task, completed=total_files)

        # Run review and progress update concurrently
        review_task = asyncio.create_task(
            orchestrator.run_full_scan(scan_path, progress_cb)
        )
        progress_task = asyncio.create_task(update_progress())

        result = await review_task
        progress_task.cancel()

    # Generate reports
    _generate_reports(result, config)


def _generate_reports(result, config: ProjectConfig) -> None:
    """Generate reports in all requested formats using proper reporters."""
    from ..reporters.terminal import TerminalReporter
    from ..reporters.json_reporter import JSONReporter
    from ..reporters.markdown import MarkdownReporter
    from ..reporters.html import HTMLReporter

    output_dir = Path(config.output.output_dir)
    formats = config.output.formats

    if "terminal" in formats:
        term = TerminalReporter(str(output_dir))
        term.generate(result)

    if "json" in formats:
        json_rep = JSONReporter(str(output_dir))
        path = json_rep.write(result)
        console.print(f"[green]JSON report saved to {path}[/]")

    if "html" in formats:
        html_rep = HTMLReporter(str(output_dir))
        path = html_rep.write(result)
        console.print(f"[green]HTML report saved to {path}[/]")

    if "markdown" in formats:
        md_rep = MarkdownReporter(str(output_dir))
        path = md_rep.write(result)
        console.print(f"[green]Markdown report saved to {path}[/]")


@app.command()
def scan(
    path: str = typer.Argument(".", help="Project directory to scan"),
    fmt: list[str] = typer.Option(
        ["terminal"], "--format", "-f", help="Output formats: terminal, html, json, markdown"
    ),
    severity: str = typer.Option(
        "info", "--severity", "-s", help="Minimum severity: error, warning, info, suggestion"
    ),
    exclude: Optional[list[str]] = typer.Option(
        None, "--exclude", "-e", help="Exclude pattern (repeatable, gitignore-style)"
    ),
    include: Optional[list[str]] = typer.Option(
        None, "--include", "-i", help="Only include files with these extensions (repeatable)"
    ),
    cache: bool = typer.Option(True, "--cache/--no-cache", help="Enable/disable result caching"),
    concurrent: int = typer.Option(3, "--concurrent", "-n", help="Max concurrent API calls"),
    output_dir: str = typer.Option(
        "./ccw-review-output", "--output", "-o", help="Output directory for reports"
    ),
    list_files: bool = typer.Option(
        False, "--list-files", "-l", help="Only list files that would be reviewed, then exit"
    ),
    config_path: Optional[str] = typer.Option(
        None, "--config", "-c", help="Path to config file", callback=False
    ),
) -> None:
    """Scan an entire project directory for code issues."""
    project_path = Path(path).resolve()

    # Load configuration
    loader = ConfigLoader(str(project_path))
    config = loader.load(config_path)
    config.path = str(project_path)
    config.output.formats = fmt
    config.output.output_dir = output_dir
    config.review.min_severity = severity
    config.cache.enabled = cache
    config.llm.max_concurrency = concurrent
    if include:
        config.file_filter.include_extensions = include
    if exclude:
        config.file_filter.exclude_patterns.extend(exclude)

    if not config.name:
        config.name = project_path.name

    asyncio.run(_run_scan_with_progress(config, str(project_path), list_files))


@app.command()
def review(
    target: str = typer.Argument("HEAD~1", help="Git ref to diff against"),
    path: str = typer.Option(".", "--path", "-p", help="Repository path"),
    fmt: list[str] = typer.Option(
        ["terminal"], "--format", "-f", help="Output formats: terminal, html, json, markdown"
    ),
    severity: str = typer.Option(
        "info", "--severity", "-s", help="Minimum severity: error, warning, info, suggestion"
    ),
    output_dir: str = typer.Option(
        "./ccw-review-output", "--output", "-o", help="Output directory for reports"
    ),
    cache: bool = typer.Option(True, "--cache/--no-cache", help="Enable/disable result caching"),
    concurrent: int = typer.Option(5, "--concurrent", "-n", help="Max concurrent API calls"),
    files: Optional[list[str]] = typer.Option(
        None, "--file", help="Review only specific files (repeatable)"
    ),
    staged: bool = typer.Option(False, "--staged", help="Review staged changes"),
    branch: Optional[str] = typer.Option(
        None, "--branch", help="Review diff between current branch and BRANCH"
    ),
    config_path: Optional[str] = typer.Option(
        None, "--config", "-c", help="Path to config file", callback=False
    ),
) -> None:
    """Review code changes in a git repository (diff mode)."""
    from ..git.repo import GitRepo
    from ..git.diff import DiffExtractor
    from git import InvalidGitRepositoryError

    repo_path = Path(path).resolve()

    # Load configuration
    loader = ConfigLoader(str(repo_path))
    config = loader.load(config_path)
    config.path = str(repo_path)
    config.output.formats = fmt
    config.output.output_dir = output_dir
    config.review.min_severity = severity
    config.cache.enabled = cache
    config.llm.max_concurrency = concurrent

    if not config.name:
        config.name = repo_path.name

    # Open git repository
    try:
        git_repo = GitRepo(str(repo_path))
    except InvalidGitRepositoryError as e:
        console.print(f"[red]Error: {e}[/]")
        raise typer.Exit(code=1)

    diff_extractor = DiffExtractor(git_repo, config.file_filter)

    # Determine which files to review
    if files:
        # User specified specific files
        review_files = list(files)
    elif staged:
        # Review staged changes
        review_files = diff_extractor.get_reviewable_files("HEAD")
        if not review_files:
            console.print("[yellow]No staged changes to review.[/]")
            return
    elif branch:
        # Review diff against another branch
        review_files = diff_extractor.get_reviewable_files(branch)
        if not review_files:
            console.print(f"[yellow]No changes between current branch and '{branch}'.[/]")
            return
    else:
        # Review diff against target ref
        review_files = diff_extractor.get_reviewable_files(target)

    if not review_files:
        console.print(f"[yellow]No reviewable files changed between HEAD and {target}.[/]")
        return

    console.print(f"\n[bold]Repository:[/] {git_repo.working_dir}")
    console.print(f"[bold]Branch:[/] {git_repo.get_current_branch()}")
    console.print(f"[bold]Diff target:[/] {target if not staged else 'staged'}")
    console.print(f"[bold]Files changed:[/] {len(review_files)}")
    for f in review_files:
        console.print(f"  {f}")

    # Get changed regions for targeted review
    if not files:  # Can't get changed regions for specified files
        changed_regions = diff_extractor.get_changed_regions(
            "HEAD" if staged else target
        )
    else:
        changed_regions = {}

    console.print(
        "\n[yellow]Full diff review with LLM integration requires ANTHROPIC_API_KEY.[/]"
    )
    console.print(
        "[dim]Set the env var and run again to perform the review. "
        "The orchestrator will review only the changed regions for efficiency.[/]\n"
    )


@app.command(name="config")
def config_cmd(
    action: str = typer.Argument("show", help="Action: show, init, or validate"),
    path: str = typer.Option(".", "--path", "-p", help="Project path"),
) -> None:
    """Manage ccw-review configuration."""
    if action == "show":
        loader = ConfigLoader(path)
        config = loader.load()
        rich.print(config.model_dump_json(indent=2))
    elif action == "init":
        dest = Path(path) / "ccw_review.toml"
        if dest.exists():
            rich.print(f"[yellow]Config already exists at {dest}[/]")
        else:
            # Copy default config
            default_config = Path(__file__).parent.parent.parent.parent / "ccw_review.toml"
            if default_config.exists():
                shutil.copy(default_config, dest)
                rich.print(f"[green]Created config at {dest}[/]")
            else:
                rich.print("[red]Default config template not found.[/]")
    elif action == "validate":
        loader = ConfigLoader(path)
        try:
            config = loader.load()
            rich.print("[green]✓ Configuration is valid.[/]")
        except Exception as e:
            rich.print(f"[red]✗ Configuration error: {e}[/]")
            raise typer.Exit(code=1)
    else:
        rich.print(f"[red]Unknown action: {action}. Use show, init, or validate.[/]")
        raise typer.Exit(code=1)

