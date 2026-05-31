"""Typer app definition for ccw-review CLI."""

from pathlib import Path
from typing import Optional

import typer

app = typer.Typer(
    name="ccw-review",
    help="LLM-driven code review agent powered by Claude",
    rich_markup_mode="rich",
    no_args_is_help=True,
)


@app.callback()
def callback(
    ctx: typer.Context,
    config: Optional[str] = typer.Option(
        None, "--config", "-c", help="Path to TOML config file"
    ),
    api_key: Optional[str] = typer.Option(
        None,
        "--api-key",
        envvar="ANTHROPIC_API_KEY",
        help="Anthropic API key (or set ANTHROPIC_API_KEY env var)",
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose logging"
    ),
) -> None:
    """LLM-driven code review agent powered by Claude."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config
    ctx.obj["api_key"] = api_key
    ctx.obj["verbose"] = verbose


# Import commands module to register command handlers
from . import commands  # noqa: E402, F401
