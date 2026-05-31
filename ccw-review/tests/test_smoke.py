"""Smoke tests for end-to-end functionality."""

import json
from pathlib import Path

import pytest

from ccw_review.config.loader import ConfigLoader
from ccw_review.config.schema import ProjectConfig
from ccw_review.engine.discovery import FileDiscovery
from ccw_review.engine.filter import FileFilter
from ccw_review.engine.chunker import FileChunker
from ccw_review.engine.cache import ReviewCache, compute_sha256
from ccw_review.llm.parser import ResponseParser
from ccw_review.llm.prompts import build_system_prompt, build_file_message, PathExtractor
from ccw_review.llm.token_counter import TokenCounter
from ccw_review.models import Finding, FileReview, ReviewResult, Severity, Category
from ccw_review.reporters import JSONReporter, MarkdownReporter, HTMLReporter


class TestSmoke:
    """End-to-end smoke tests across all modules."""

    def test_full_pipeline_no_llm(self, temp_project):
        """Test the complete pipeline without actual LLM calls."""
        # Config
        config = ProjectConfig(name="test", path=str(temp_project))

        # Discovery
        discovery = FileDiscovery(str(temp_project))
        files = discovery.discover_from_scan()

        # Filter
        file_filter = FileFilter(config.file_filter, str(temp_project))
        filtered = file_filter.filter(files)

        assert len(filtered) > 0, "Should find at least one reviewable file"

        # Chunking
        chunker = FileChunker(
            max_tokens_per_call=config.llm.max_file_tokens
        )
        chunker.set_project_root(str(temp_project))
        batches = chunker.chunk(filtered)

        assert len(batches) > 0, "Should produce at least one batch"

    def test_config_loader_cascade(self, temp_project):
        """Test that config loader works with project defaults."""
        loader = ConfigLoader(str(temp_project))
        config = loader.load()

        assert isinstance(config, ProjectConfig)
        assert config.llm.model == "claude-sonnet-4-20250514"
        assert config.llm.temperature == 0.1
        assert config.file_filter.respect_gitignore is True

    def test_cache_save_and_retrieve(self, tmp_path):
        """Test cache save and retrieve."""
        cache_file = tmp_path / "test_cache.json"
        cache = ReviewCache(cache_file, ttl_days=7)

        finding = Finding(
            file="test.js",
            severity=Severity.WARNING,
            category=Category.PERFORMANCE,
            title="Slow loop",
            description="Loop is slow",
            suggestion="Use map instead",
        )
        review = FileReview(
            file_path="test.js",
            sha256="abc123",
            findings=[finding],
        )

        cache.put("test.js", "abc123", review)
        assert cache.size() == 1

        retrieved = cache.get("test.js", "abc123")
        assert retrieved is not None
        assert retrieved.file_path == "test.js"
        assert len(retrieved.findings) == 1
        assert retrieved.findings[0].title == "Slow loop"

    def test_cache_invalidation(self, tmp_path):
        """Test cache invalidation."""
        cache_file = tmp_path / "test_cache.json"
        cache = ReviewCache(cache_file, ttl_days=7)

        review = FileReview(file_path="test.js", sha256="abc", findings=[])
        cache.put("test.js", "abc", review)
        assert cache.size() == 1

        removed = cache.invalidate("test.js")
        assert removed == 1
        assert cache.size() == 0

        # Retrieving should return None
        assert cache.get("test.js", "abc") is None

    def test_parser_clean_json(self):
        """Test parser with clean JSON."""
        parser = ResponseParser()
        response = json.dumps({
            "findings": [{
                "file": "test.js",
                "severity": "error",
                "category": "security",
                "title": "SQL Injection",
                "description": "Found SQL injection vulnerability.",
                "suggestion": "Use parameterized queries.",
                "line_start": 5,
                "line_end": 5,
            }]
        })

        findings = parser.parse(response)
        assert len(findings) == 1
        assert findings[0].title == "SQL Injection"
        assert findings[0].severity == Severity.ERROR
        assert findings[0].category == Category.SECURITY

    def test_parser_markdown_fence(self):
        """Test parser extracts JSON from markdown fences."""
        parser = ResponseParser()
        response = """```json
{
    "findings": [
        {
            "file": "app.py",
            "severity": "warning",
            "category": "logic",
            "title": "None check missing",
            "description": "Variable may be None.",
            "suggestion": "Add None check."
        }
    ]
}
```"""

        findings = parser.parse(response)
        assert len(findings) == 1
        assert findings[0].file == "app.py"

    def test_parser_empty_findings(self):
        """Test parser with empty findings."""
        parser = ResponseParser()
        findings = parser.parse('{"findings": []}')
        assert findings == []

    def test_parser_invalid_json(self):
        """Test parser handles invalid JSON gracefully."""
        parser = ResponseParser()
        with pytest.raises(ValueError):
            parser.parse("not json at all")

    def test_token_counter(self):
        """Test token counting."""
        tc = TokenCounter()
        count = tc.count("function hello() { return 42; }")
        assert count > 0
        assert isinstance(count, int)

    def test_sha256_computation(self):
        """Test SHA-256 computation."""
        h1 = compute_sha256("hello world")
        h2 = compute_sha256("hello world")
        h3 = compute_sha256("different")

        assert h1 == h2, "Same content should produce same hash"
        assert h1 != h3, "Different content should produce different hash"
        assert len(h1) == 64  # SHA-256 hex is 64 chars

    def test_system_prompt_building(self):
        """Test system prompt generation."""
        prompt = build_system_prompt(
            categories=["security", "performance"],
            language_hints=[".js", ".py"],
        )
        assert "Security" in prompt
        assert "Performance" in prompt
        assert "JavaScript" in prompt
        assert "Python" in prompt

    def test_path_extractor(self):
        """Test language hint extraction."""
        hints = PathExtractor.get_language_hints([
            "src/auth.js",
            "src/main.py",
            "src/style.css",
            "src/schema.sql",
        ])
        assert ".js" in hints
        assert ".py" in hints
        assert ".css" not in hints  # Not in LANGUAGE_PROMPTS

    def test_json_reporter(self, sample_review_result):
        """Test JSON reporter output."""
        reporter = JSONReporter()
        output = reporter.generate(sample_review_result)

        data = json.loads(output)
        assert data["total_findings"] == 1
        assert data["mode"] == "full"
        assert len(data["files"]) == 1
        assert data["files"][0]["findings"][0]["title"] == "Test finding"

    def test_markdown_reporter(self, sample_review_result):
        """Test Markdown reporter output."""
        reporter = MarkdownReporter()
        output = reporter.generate(sample_review_result)

        assert "Code Review Report" in output
        assert "Test finding" in output
        assert "FULL" in output

    def test_html_reporter(self, sample_review_result):
        """Test HTML reporter output."""
        reporter = HTMLReporter()
        output = reporter.generate(sample_review_result)

        assert "<!DOCTYPE html>" in output
        assert "Test finding" in output
        assert "FULL" in output
