"""Pydantic v2 models for configuration validation."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class LLMConfig(BaseModel):
    """LLM/Claude API configuration."""

    model: str = "claude-sonnet-4-20250514"
    """Claude model to use for reviews."""

    max_tokens: int = 8192
    """Maximum tokens in the response."""

    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    """Temperature for consistent, deterministic reviews."""

    max_concurrency: int = Field(default=5, ge=1, le=20)
    """Maximum concurrent API calls."""

    max_file_tokens: int = Field(default=150_000, ge=10_000, le=200_000)
    """Maximum input tokens per API call batch. Reserve ~50K for response + overhead."""

    cache_prompt: bool = True
    """Enable Anthropic prompt caching on the system prompt."""

    thinking_budget: int = Field(default=2000, ge=0, le=16_000)
    """Extended thinking token budget. Set to 0 to disable."""

    api_key: str | None = None
    """Anthropic API key. Loaded from env var ANTHROPIC_API_KEY if not set."""


class FileFilterConfig(BaseModel):
    """File filtering rules."""

    include_extensions: list[str] = Field(default_factory=list)
    """Only include files with these extensions. Empty = all recognized extensions."""

    exclude_extensions: list[str] = Field(
        default_factory=lambda: [
            ".lock",
            ".json",
            ".svg",
            ".png",
            ".ico",
            ".woff2",
            ".map",
            ".min.js",
            ".min.css",
        ]
    )
    """Exclude files with these extensions."""

    exclude_patterns: list[str] = Field(
        default_factory=lambda: [
            "node_modules",
            ".next",
            ".git",
            "__pycache__",
            ".venv",
            "venv",
            "*.min.js",
            "*.min.css",
            "package-lock.json",
            ".yarn",
            "*.pb.go",
            "*.generated.*",
            "dist",
            "build",
            ".tox",
            ".mypy_cache",
            ".pytest_cache",
            ".ruff_cache",
        ]
    )
    """Glob patterns to exclude (gitignore-style)."""

    respect_gitignore: bool = True
    """Whether to respect .gitignore rules."""

    max_file_size_kb: int = Field(default=200, ge=1)
    """Skip files larger than this."""

    exclude_binary: bool = True
    """Automatically skip binary files."""


class CacheConfig(BaseModel):
    """Review result caching configuration."""

    enabled: bool = True
    """Enable SHA-256 based result caching."""

    store_path: str = ".ccw_review_cache.json"
    """Path to the cache file (relative to project root)."""

    ttl_days: int = Field(default=7, ge=1, le=365)
    """Cache entry time-to-live in days."""


class ReviewConfig(BaseModel):
    """Review behavior configuration."""

    categories: list[str] = Field(
        default_factory=lambda: [
            "security",
            "performance",
            "logic",
            "maintainability",
            "style",
        ]
    )
    """Categories to check for."""

    min_severity: str = "suggestion"
    """Minimum severity to report (error, warning, info, suggestion)."""

    rules: dict[str, Any] = Field(default_factory=dict)
    """Language-specific custom rules."""


class OutputConfig(BaseModel):
    """Output/reporting configuration."""

    formats: list[str] = Field(default_factory=lambda: ["terminal"])
    """Output formats: terminal, html, json, markdown."""

    output_dir: str = "./ccw-review-output"
    """Directory for generated reports."""

    show_code_context: bool = True
    """Include code snippets in reports."""

    terminal_theme: str = "monokai"
    """Syntax highlighting theme for terminal output."""


class ProjectConfig(BaseModel):
    """Top-level project configuration."""

    name: str = ""
    """Display name for the project under review."""

    path: str = "."
    """Root path of the project to review."""

    llm: LLMConfig = Field(default_factory=LLMConfig)
    """LLM configuration."""

    file_filter: FileFilterConfig = Field(default_factory=FileFilterConfig)
    """File filtering rules."""

    cache: CacheConfig = Field(default_factory=CacheConfig)
    """Caching configuration."""

    review: ReviewConfig = Field(default_factory=ReviewConfig)
    """Review behavior configuration."""

    output: OutputConfig = Field(default_factory=OutputConfig)
    """Output configuration."""
