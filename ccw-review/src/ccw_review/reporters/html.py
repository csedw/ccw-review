"""HTML reporter for self-contained, browser-viewable reports.

Uses Jinja2 for template rendering.
"""

from pathlib import Path

from ..models.review import ReviewResult
from .base import BaseReporter


# Self-contained HTML template with inline CSS
HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Code Review Report — {{ result.mode.upper() }} Mode</title>
<style>
  :root {
    --bg: #0d1117;
    --bg-card: #161b22;
    --bg-hover: #1c2129;
    --border: #30363d;
    --text: #c9d1d9;
    --text-dim: #8b949e;
    --accent: #58a6ff;
    --error: #f85149;
    --warning: #d2991d;
    --info: #58a6ff;
    --suggestion: #8b949e;
    --success: #3fb950;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.6;
    padding: 2rem;
    max-width: 1000px;
    margin: 0 auto;
  }
  h1 { color: var(--accent); margin-bottom: 0.5rem; font-size: 1.8rem; }
  h2 { color: var(--text); margin: 2rem 0 1rem; font-size: 1.3rem; border-bottom: 1px solid var(--border); padding-bottom: 0.5rem; }
  h3 { color: var(--accent); margin: 1.5rem 0 0.5rem; font-size: 1.1rem; }
  h4 { margin: 1rem 0 0.3rem; font-size: 1rem; }

  .meta { display: flex; gap: 1.5rem; flex-wrap: wrap; color: var(--text-dim); margin-bottom: 1.5rem; }
  .meta span { background: var(--bg-card); padding: 0.3rem 0.8rem; border-radius: 6px; border: 1px solid var(--border); }

  .summary-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 1rem; margin: 1rem 0; }
  .card { background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px; padding: 1.2rem; text-align: center; }
  .card .num { font-size: 2rem; font-weight: 700; display: block; }
  .card .label { font-size: 0.8rem; color: var(--text-dim); text-transform: uppercase; letter-spacing: 0.5px; }
  .card.error .num { color: var(--error); }
  .card.warning .num { color: var(--warning); }
  .card.info .num { color: var(--info); }
  .card.suggestion .num { color: var(--suggestion); }

  table { width: 100%; border-collapse: collapse; margin: 1rem 0; }
  th { text-align: left; padding: 0.5rem 1rem; background: var(--bg-card); border: 1px solid var(--border); font-size: 0.85rem; text-transform: uppercase; color: var(--text-dim); }
  td { padding: 0.5rem 1rem; border: 1px solid var(--border); }

  .file-section { background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px; padding: 1rem; margin: 1rem 0; }
  .file-section h3 { margin-top: 0; }
  .file-section h3 code { font-size: 0.9rem; }

  .finding { margin: 0.8rem 0; padding: 0.8rem 1rem; border-left: 3px solid var(--border); border-radius: 0 6px 6px 0; background: var(--bg-hover); }
  .finding.error { border-color: var(--error); }
  .finding.warning { border-color: var(--warning); }
  .finding.info { border-color: var(--info); }
  .finding.suggestion { border-color: var(--suggestion); }

  .finding-header { display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.5rem; }
  .badge { display: inline-block; padding: 0.15rem 0.5rem; border-radius: 20px; font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; }
  .badge.error { background: rgba(248,81,73,0.15); color: var(--error); }
  .badge.warning { background: rgba(210,153,29,0.15); color: var(--warning); }
  .badge.info { background: rgba(88,166,255,0.15); color: var(--info); }
  .badge.suggestion { background: rgba(139,148,158,0.15); color: var(--suggestion); }
  .badge.category { background: rgba(88,166,255,0.08); color: var(--accent); font-weight: 400; }

  .location { font-size: 0.8rem; color: var(--text-dim); font-family: monospace; }
  .suggestion-block { margin-top: 0.5rem; padding: 0.5rem 0.8rem; background: rgba(63,185,80,0.1); border-radius: 4px; border-left: 2px solid var(--success); }
  .suggestion-block strong { color: var(--success); }

  details { margin: 0.5rem 0; }
  summary { cursor: pointer; color: var(--accent); font-size: 0.85rem; }
  pre { background: #0d1117; border: 1px solid var(--border); border-radius: 6px; padding: 1rem; overflow-x: auto; margin: 0.5rem 0; }
  code { font-family: 'Fira Code', 'Cascadia Code', 'Consolas', monospace; font-size: 0.85rem; }

  .no-issues { text-align: center; padding: 3rem; color: var(--success); font-size: 1.2rem; }

  .footer { text-align: center; color: var(--text-dim); font-size: 0.8rem; margin-top: 3rem; padding-top: 1rem; border-top: 1px solid var(--border); }
</style>
</head>
<body>

<h1>🔍 Code Review Report</h1>
<div class="meta">
  <span>Mode: {{ result.mode.upper() }}</span>
  <span>Project: {{ result.project_root }}</span>
  <span>Files: {{ result.files_reviewed|length }}</span>
  <span>Findings: {{ result.total_findings }}</span>
  <span>Time: {{ "%.1f"|format(result.elapsed_time_sec) }}s</span>
</div>

<div class="summary-cards">
  <div class="card error">
    <span class="num">{{ result.summary_by_severity.get('error', 0) }}</span>
    <span class="label">Errors</span>
  </div>
  <div class="card warning">
    <span class="num">{{ result.summary_by_severity.get('warning', 0) }}</span>
    <span class="label">Warnings</span>
  </div>
  <div class="card info">
    <span class="num">{{ result.summary_by_severity.get('info', 0) }}</span>
    <span class="label">Info</span>
  </div>
  <div class="card suggestion">
    <span class="num">{{ result.summary_by_severity.get('suggestion', 0) }}</span>
    <span class="label">Suggestions</span>
  </div>
</div>

{% if result.total_findings == 0 %}
<div class="no-issues">✅ No issues found! Great job!</div>
{% else %}

<h2>📁 Findings by Category</h2>
<table>
<tr><th>Category</th><th>Count</th></tr>
{% for cat, count in result.summary_by_category.items()|sort(attribute='1', reverse=True) %}
{% if count > 0 %}
<tr><td>{{ cat.capitalize() }}</td><td>{{ count }}</td></tr>
{% endif %}
{% endfor %}
</table>

<h2>🔎 Detailed Findings</h2>

{% for fr in result.files_reviewed %}
{% if fr.findings %}
<div class="file-section">
  <h3>📄 <code>{{ fr.file_path }}</code></h3>
  {% for f in fr.findings|sort(attribute='severity.weight', reverse=True) %}
  <div class="finding {{ f.severity.value }}">
    <div class="finding-header">
      <span class="badge {{ f.severity.value }}">{{ f.severity.value }}</span>
      <span class="badge category">{{ f.category.value }}</span>
      <strong>{{ f.title }}</strong>
      {% if f.line_start %}
      <span class="location">L{{ f.line_start }}{% if f.line_end and f.line_end != f.line_start %}-L{{ f.line_end }}{% endif %}</span>
      {% endif %}
    </div>
    <p>{{ f.description }}</p>
    {% if f.suggestion %}
    <div class="suggestion-block">
      <strong>💡 Fix:</strong> {{ f.suggestion }}
    </div>
    {% endif %}
    {% if f.code_snippet %}
    <details>
      <summary>📝 Code Snippet</summary>
      <pre><code>{{ f.code_snippet | e }}</code></pre>
    </details>
    {% endif %}
  </div>
  {% endfor %}
</div>
{% endif %}
{% endfor %}

{% endif %}

<div class="footer">
  Report generated by <strong>ccw-review</strong>
</div>

</body>
</html>"""


class HTMLReporter(BaseReporter):
    """Generates self-contained HTML reports with inline CSS.

    Uses Jinja2 for template rendering. The output is a single HTML file
    that can be viewed in any browser without external dependencies.
    """

    def __init__(self, output_dir: str | Path = "./ccw-review-output"):
        super().__init__(output_dir)

    def generate(self, result: ReviewResult) -> str:
        """Generate HTML report string.

        Args:
            result: The complete review result.

        Returns:
            Complete HTML document as a string.
        """
        try:
            from jinja2 import Template

            template = Template(HTML_TEMPLATE)
            return template.render(result=result)
        except ImportError:
            # Fallback: simple string interpolation
            return self._generate_fallback(result)

    def write(self, result: ReviewResult, filename: str | None = None) -> Path:
        """Write HTML report to file.

        Args:
            result: The complete review result.
            filename: Optional filename. Default: review.html.

        Returns:
            Path to the written file.
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / (filename or "review.html")

        content = self.generate(result)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)

        return output_path

    def _generate_fallback(self, result: ReviewResult) -> str:
        """Minimal HTML generation without Jinja2."""
        findings_html = ""
        for fr in result.files_reviewed:
            for f in fr.findings:
                findings_html += (
                    f'<div class="finding {f.severity.value}">'
                    f'<span class="badge {f.severity.value}">{f.severity.value.upper()}</span> '
                    f'<span class="badge category">{f.category.value}</span> '
                    f'<strong>{f.title}</strong>'
                    f'<p>{f.description}</p>'
                    f'<p class="suggestion">💡 Fix: {f.suggestion}</p>'
                    f'</div>'
                )

        return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Code Review Report</title></head>
<body>
<h1>Code Review Report</h1>
<p>Mode: {result.mode} | Files: {len(result.files_reviewed)} | Findings: {result.total_findings}</p>
{findings_html}
</body>
</html>"""
