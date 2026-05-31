"""Pytest fixtures for ccw-review tests."""

import os
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def temp_project(tmp_path):
    """Create a temporary project directory with sample files."""
    project_dir = tmp_path / "test-project"
    project_dir.mkdir()

    # Create some source files
    src_dir = project_dir / "src"
    src_dir.mkdir()

    (src_dir / "app.js").write_text("""const express = require('express');
const app = express();

app.get('/user/:id', (req, res) => {
    const query = "SELECT * FROM users WHERE id = '" + req.params.id + "'";
    db.query(query, (err, result) => {
        if (err) throw err;
        res.json(result);
    });
});

module.exports = app;
""")

    (src_dir / "utils.py").write_text("""import os

def get_api_key():
    # BAD: hardcoded secret
    api_key = "sk-1234567890abcdef"
    return api_key

def process_items(items=[]):
    # BAD: mutable default argument
    for item in items:
        print(item)
    items.append("done")
    return items
""")

    # Create a .gitignore
    (project_dir / ".gitignore").write_text("node_modules/\n*.log\n")

    # Create files that should be filtered
    (project_dir / "node_modules").mkdir(exist_ok=True)
    (src_dir / "bundle.min.js").write_text("minified...")

    return project_dir


@pytest.fixture
def sample_config():
    """Create a minimal ProjectConfig for testing."""
    from ccw_review.config.schema import ProjectConfig

    return ProjectConfig(
        name="test-project",
        path=".",
    )


@pytest.fixture
def sample_finding():
    """Create a sample Finding for testing."""
    from ccw_review.models import Finding, Severity, Category

    return Finding(
        file="test.js",
        severity=Severity.ERROR,
        category=Category.SECURITY,
        title="Test finding",
        description="A test issue for unit tests.",
        suggestion="Fix the test issue.",
        line_start=10,
    )


@pytest.fixture
def sample_review_result(sample_finding):
    """Create a sample ReviewResult for testing reporters."""
    from ccw_review.models import FileReview, ReviewResult

    review = FileReview(
        file_path="src/test.js",
        sha256="abc123def456",
        findings=[sample_finding],
        token_usage={"input_tokens": 100, "output_tokens": 50},
    )

    result = ReviewResult(mode="full", project_root="/tmp/test")
    result.files_reviewed = [review]
    result.finalize()

    return result
