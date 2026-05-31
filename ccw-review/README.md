# CCW Review

LLM-driven code review agent powered by Claude.

## Features

- **LLM-driven analysis**: Uses Claude API for intelligent code review
- **Dual modes**: Git diff review and full project scan
- **Multiple formats**: Terminal (colored), HTML, JSON, Markdown
- **Smart caching**: SHA-256 based result caching with configurable TTL
- **Git-aware**: Respects .gitignore, reviews staged/unstaged changes

## Quick Start

```bash
# Install
pip install -e .

# Set API key
export ANTHROPIC_API_KEY=your-key-here

# Scan a project
ccw-review scan ./my-project

# Review git changes
ccw-review review --staged -p ./my-project
```

## Configuration

Run `ccw-review config init` to create a `ccw_review.toml` in your project.
