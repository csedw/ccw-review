"""JSON reporter for machine-readable output."""

import json
from pathlib import Path

from ..models.review import ReviewResult
from .base import BaseReporter


class JSONReporter(BaseReporter):
    """Generates machine-readable JSON reports.

    Suitable for CI/CD pipelines, automated processing, and integrations.

    Output schema:
    {
        "mode": "full" | "diff",
        "project_root": "...",
        "total_findings": N,
        "summary_by_severity": {"error": N, ...},
        "summary_by_category": {"security": N, ...},
        "elapsed_time_sec": float,
        "files": [
            {
                "path": "...",
                "sha256": "...",
                "findings": [
                    {
                        "file": "...",
                        "severity": "error",
                        "category": "security",
                        "title": "...",
                        "description": "...",
                        "suggestion": "...",
                        "line_start": N | null,
                        "line_end": N | null,
                        "code_snippet": "..." | null,
                        "rule_id": "..." | null
                    }
                ],
                "token_usage": {...}
            }
        ]
    }
    """

    def __init__(self, output_dir: str | Path = "./ccw-review-output"):
        super().__init__(output_dir)

    def generate(self, result: ReviewResult) -> str:
        """Generate JSON report string.

        Args:
            result: The complete review result.

        Returns:
            Formatted JSON string.
        """
        data = self._serialize(result)
        return json.dumps(data, indent=2, ensure_ascii=False)

    def write(self, result: ReviewResult, filename: str | None = None) -> Path:
        """Write JSON report to file.

        Args:
            result: The complete review result.
            filename: Optional filename. Default: review.json.

        Returns:
            Path to the written file.
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / (filename or "review.json")

        json_str = self.generate(result)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(json_str)

        return output_path

    def _serialize(self, result: ReviewResult) -> dict:
        """Serialize a ReviewResult to a JSON-compatible dict."""
        files_data = []
        for fr in result.files_reviewed:
            file_entry = {
                "path": fr.file_path,
                "sha256": fr.sha256,
                "findings": [],
                "token_usage": fr.token_usage,
                "review_time_ms": fr.review_time_ms,
            }
            for f in fr.findings:
                file_entry["findings"].append({
                    "file": f.file,
                    "severity": f.severity.value,
                    "category": f.category.value,
                    "title": f.title,
                    "description": f.description,
                    "suggestion": f.suggestion,
                    "line_start": f.line_start,
                    "line_end": f.line_end,
                    "code_snippet": f.code_snippet,
                    "rule_id": f.rule_id,
                })
            files_data.append(file_entry)

        return {
            "mode": result.mode,
            "project_root": result.project_root,
            "total_findings": result.total_findings,
            "files_reviewed": len(result.files_reviewed),
            "files_skipped": len(result.files_skipped),
            "summary_by_severity": result.summary_by_severity,
            "summary_by_category": result.summary_by_category,
            "elapsed_time_sec": result.elapsed_time_sec,
            "total_token_usage": result.total_token_usage,
            "files": files_data,
        }
