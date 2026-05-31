"""Configuration loading with cascade: defaults < user < project < CLI < env vars."""

import os
import sys
import tomllib
from pathlib import Path
from typing import Any

from .schema import ProjectConfig


class ConfigLoader:
    """Loads and merges configuration from multiple sources.

    Priority (lowest to highest):
    1. Built-in defaults (from schema)
    2. User config file (~/.ccw_review.toml)
    3. Project config file (ccw_review.toml in project root)
    4. Environment variables (CCW_REVIEW_*)
    5. CLI overrides (applied separately by commands.py)
    """

    def __init__(self, project_path: str | None = None):
        self.project_path = Path(project_path or ".").resolve()

    def load(self, config_path: str | None = None) -> ProjectConfig:
        """Load and merge configuration from all sources.

        Args:
            config_path: Optional explicit path to a TOML config file.
                         Overrides the default cascade.

        Returns:
            A fully merged ProjectConfig.
        """
        if config_path:
            # Explicit config path — load directly without cascade
            data = self._load_toml(Path(config_path))
            return ProjectConfig(**data)

        # Start with defaults
        merged = {}

        # Layer 1: User config
        user_config = self._load_user_config()
        if user_config:
            merged = self._deep_merge(merged, user_config)

        # Layer 2: Project config
        project_config = self._load_project_config()
        if project_config:
            merged = self._deep_merge(merged, project_config)

        # Layer 3: Environment variables
        env_config = self._load_env_config()
        if env_config:
            merged = self._deep_merge(merged, env_config)

        return ProjectConfig(**merged)

    def _load_user_config(self) -> dict[str, Any] | None:
        """Load ~/.ccw_review.toml if it exists."""
        user_path = Path.home() / ".ccw_review.toml"
        return self._load_toml(user_path)

    def _load_project_config(self) -> dict[str, Any] | None:
        """Load ccw_review.toml from project root if it exists."""
        project_config_path = self.project_path / "ccw_review.toml"
        return self._load_toml(project_config_path)

    def _load_env_config(self) -> dict[str, Any]:
        """Extract CCW_REVIEW_* environment variables into config dict.

        Maps environment variables like:
            CCW_REVIEW_LLM_MODEL -> {"llm": {"model": "..."}}
            CCW_REVIEW_OUTPUT_FORMATS -> {"output": {"formats": ["...", "..."]}}
        """
        config: dict[str, Any] = {}
        prefix = "CCW_REVIEW_"

        for key, value in os.environ.items():
            if not key.startswith(prefix):
                continue

            # Remove prefix and split by underscore
            config_key = key[len(prefix):].lower()  # e.g., "llm_model"

            # Navigate to the right nested path
            parts = config_key.split("_")
            target = config
            for part in parts[:-1]:
                target = target.setdefault(part, {})
            # Parse value
            target[parts[-1]] = self._parse_env_value(value)

        return config

    @staticmethod
    def _parse_env_value(value: str) -> Any:
        """Parse an environment variable value to the appropriate type."""
        # Booleans
        if value.lower() in ("true", "yes", "1"):
            return True
        if value.lower() in ("false", "no", "0"):
            return False
        # Integers
        try:
            return int(value)
        except ValueError:
            pass
        # Floats
        try:
            return float(value)
        except ValueError:
            pass
        # Comma-separated lists
        if "," in value:
            return [v.strip() for v in value.split(",")]
        # String
        return value

    @staticmethod
    def _load_toml(path: Path) -> dict[str, Any] | None:
        """Load and parse a TOML file. Returns None if file doesn't exist."""
        if not path.is_file():
            return None

        try:
            with open(path, "rb") as f:
                return tomllib.load(f)
        except Exception as e:
            print(f"Warning: Failed to parse config file {path}: {e}", file=sys.stderr)
            return None

    @staticmethod
    def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
        """Recursively merge two dicts. Override values take precedence."""
        result = dict(base)
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = ConfigLoader._deep_merge(result[key], value)
            else:
                result[key] = value
        return result
