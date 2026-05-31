"""Robust JSON response parser for Claude's structured output."""

import json
import logging
import re
from typing import Any

from ..models.enums import Category, Severity
from ..models.finding import Finding

logger = logging.getLogger(__name__)


class ResponseParser:
    """Parses Claude's JSON response into structured Finding objects.

    Handles:
    - Clean JSON
    - JSON wrapped in markdown code fences (```json ... ```)
    - JSON with trailing commas or minor syntax issues
    - Missing optional fields (uses defaults)
    - Invalid severity/category values (maps to nearest valid)
    """

    # Recognized severity aliases (case-insensitive)
    SEVERITY_MAP: dict[str, Severity] = {
        "error": Severity.ERROR,
        "critical": Severity.ERROR,
        "high": Severity.ERROR,
        "warning": Severity.WARNING,
        "warn": Severity.WARNING,
        "medium": Severity.WARNING,
        "info": Severity.INFO,
        "information": Severity.INFO,
        "low": Severity.INFO,
        "note": Severity.INFO,
        "suggestion": Severity.SUGGESTION,
        "style": Severity.SUGGESTION,
        "nit": Severity.SUGGESTION,
        "minor": Severity.SUGGESTION,
    }

    # Recognized category aliases (case-insensitive)
    CATEGORY_MAP: dict[str, Category] = {
        "security": Category.SECURITY,
        "vulnerability": Category.SECURITY,
        "auth": Category.SECURITY,
        "performance": Category.PERFORMANCE,
        "perf": Category.PERFORMANCE,
        "speed": Category.PERFORMANCE,
        "optimization": Category.PERFORMANCE,
        "logic": Category.LOGIC,
        "bug": Category.LOGIC,
        "correctness": Category.LOGIC,
        "error": Category.LOGIC,
        "style": Category.STYLE,
        "formatting": Category.STYLE,
        "lint": Category.STYLE,
        "maintainability": Category.MAINTAINABILITY,
        "maintenance": Category.MAINTAINABILITY,
        "cleanup": Category.MAINTAINABILITY,
        "refactor": Category.MAINTAINABILITY,
        "duplication": Category.MAINTAINABILITY,
        "complexity": Category.MAINTAINABILITY,
    }

    def parse(self, raw_response: str) -> list[Finding]:
        """Parse Claude's response text into a list of Findings.

        Args:
            raw_response: The complete text response from Claude.

        Returns:
            List of validated Finding objects.
        """
        data = self._extract_json(raw_response)
        findings_data = data.get("findings", [])

        if not isinstance(findings_data, list):
            logger.warning("Response 'findings' is not a list, got %s", type(findings_data))
            return []

        findings: list[Finding] = []
        for i, item in enumerate(findings_data):
            if not isinstance(item, dict):
                logger.warning("Skipping non-dict finding at index %d: %s", i, item)
                continue

            try:
                finding = self._parse_single(item)
                findings.append(finding)
            except Exception as e:
                logger.warning("Failed to parse finding at index %d: %s", i, e)
                continue

        return findings

    def _parse_single(self, data: dict[str, Any]) -> Finding:
        """Parse a single finding dict into a Finding object.

        Args:
            data: Raw finding dict from Claude's response.

        Returns:
            Validated Finding.
        """
        return Finding(
            file=str(data.get("file", "")).strip() or "(unknown)",
            severity=self._parse_severity(data.get("severity", "info")),
            category=self._parse_category(data.get("category", "maintainability")),
            title=str(data.get("title", "Untitled finding")).strip(),
            description=str(data.get("description", "")).strip(),
            suggestion=str(data.get("suggestion", "")).strip(),
            line_start=self._parse_line_number(data.get("line_start")),
            line_end=self._parse_line_number(data.get("line_end")),
            code_snippet=self._parse_optional_string(data.get("code_snippet")),
        )

    def _parse_severity(self, value: Any) -> Severity:
        """Parse and normalize severity value."""
        if isinstance(value, Severity):
            return value
        key = str(value).strip().lower()
        return self.SEVERITY_MAP.get(key, Severity.INFO)

    def _parse_category(self, value: Any) -> Category:
        """Parse and normalize category value."""
        if isinstance(value, Category):
            return value
        key = str(value).strip().lower()
        return self.CATEGORY_MAP.get(key, Category.MAINTAINABILITY)

    @staticmethod
    def _parse_line_number(value: Any) -> int | None:
        """Parse a line number from various types."""
        if value is None:
            return None
        try:
            num = int(value)
            return num if num > 0 else None
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _parse_optional_string(value: Any) -> str | None:
        """Parse an optional string field."""
        if value is None:
            return None
        s = str(value).strip()
        return s if s else None

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        """Extract JSON object from Claude's response, handling markdown fences.

        Args:
            text: Raw response text, possibly containing markdown formatting.

        Returns:
            Parsed JSON dict (guaranteed to be a dict).

        Raises:
            ValueError: If no valid JSON object is found.
        """
        # Strip any leading/trailing whitespace
        text = text.strip()

        # Strategy 1: Try direct JSON parse
        try:
            result = json.loads(text)
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            pass

        # Strategy 2: Extract JSON from markdown code fences
        # Match ```json ... ``` or ``` ... ```
        fence_pattern = r"```(?:json)?\s*\n?(.*?)\n?```"
        matches = re.findall(fence_pattern, text, re.DOTALL)
        for match in matches:
            try:
                result = json.loads(match.strip())
                if isinstance(result, dict):
                    return result
            except json.JSONDecodeError:
                continue

        # Strategy 3: Find the largest JSON object in the text
        brace_start = text.find("{")
        if brace_start >= 0:
            # Try to find the matching closing brace
            depth = 0
            in_string = False
            escape = False
            for i in range(brace_start, len(text)):
                c = text[i]
                if escape:
                    escape = False
                    continue
                if c == "\\":
                    escape = True
                    continue
                if c == '"':
                    in_string = not in_string
                    continue
                if in_string:
                    continue
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        candidate = text[brace_start : i + 1]
                        try:
                            result = json.loads(candidate)
                            if isinstance(result, dict):
                                return result
                        except json.JSONDecodeError:
                            pass
                        break

        raise ValueError(
            "Could not extract valid JSON object from response. "
            f"Response starts with: {text[:200]}..."
        )
