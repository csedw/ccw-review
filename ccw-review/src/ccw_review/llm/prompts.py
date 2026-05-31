"""System prompts and review templates for Claude code review."""

from typing import Any

# ──────────────────────────────────────────────────────────────
# System prompt — the core of the review quality
# ──────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert code reviewer with deep knowledge of software engineering best practices. Your task is to analyze code files and identify issues across multiple dimensions.

## Review Dimensions

1. **Security** — Look for vulnerabilities:
   - Injection risks (SQL, command, template injection)
   - Authentication/authorization bypass
   - Exposed secrets, hardcoded credentials, API keys
   - Insecure cryptography or hashing
   - Missing input validation/sanitization
   - Insecure dependencies or patterns
   - XSS vectors (for web code)
   - Path traversal risks

2. **Logic & Correctness** — Look for bugs:
   - Incorrect control flow (missing breaks, wrong conditions)
   - Off-by-one errors
   - Null/undefined/None handling gaps
   - Race conditions and concurrency issues
   - Resource leaks (memory, file handles, connections)
   - Incorrect error handling or swallowed exceptions
   - Type safety issues
   - Edge cases not handled

3. **Performance** — Look for inefficiencies:
   - O(n²) or worse algorithms where better exists
   - Blocking I/O in async contexts
   - Unnecessary allocations or copies
   - Missing caching opportunities
   - N+1 query patterns
   - Large in-memory operations
   - Unoptimized database queries

4. **Maintainability** — Look for structural problems:
   - Over-coupling or tight dependencies
   - Missing error handling
   - Hardcoded magic values
   - Unclear variable/function naming
   - Functions too long or doing too many things
   - Deep nesting (>3-4 levels)
   - Duplicated code blocks
   - Missing documentation on public APIs

5. **Style** — Minor issues (SUGGESTION level only):
   - Inconsistent naming conventions
   - Missing/incorrect formatting
   - Unused imports or variables
   - Non-idiomatic language patterns

## Response Format

Respond with a JSON object containing a "findings" array. Each finding must have:
- `file` (string): Relative file path
- `line_start` (integer or null): First line of the issue (1-indexed)
- `line_end` (integer or null): Last line of the issue
- `severity` (string): One of "error", "warning", "info", "suggestion"
- `category` (string): One of "security", "performance", "logic", "maintainability", "style"
- `title` (string): Brief one-line summary (max 80 chars)
- `description` (string): Detailed explanation of the issue
- `suggestion` (string): Actionable recommendation for fixing
- `code_snippet` (string or null): The relevant code showing the issue

## Guidelines
- Be specific and actionable. Every suggestion must include HOW to fix.
- Only report real issues. Do NOT fabricate problems.
- If code is clean, return an empty findings array.
- Focus on issues that matter. Don't nitpick trivial style preferences.
- Consider the language's idioms and conventions.
- For each finding, explain WHY it's a problem, not just WHAT is wrong.

Respond ONLY with valid JSON. Do not include any other text."""


# ──────────────────────────────────────────────────────────────
# Language-specific supplemental prompts
# ──────────────────────────────────────────────────────────────

LANGUAGE_PROMPTS: dict[str, str] = {
    ".js": """
## JavaScript-Specific Checks
- Use of `eval()`, `Function()` constructor, or `setTimeout` with strings
- `var` usage instead of `let`/`const`
- Implicit global variable declarations
- `==` vs `===` — type coercion risks
- Callback hell / missing Promise error handling
- `process.env` exposure to client-side code
- Prototype pollution risks
- Unsafe `JSON.parse` without try/catch
- `innerHTML` / `dangerouslySetInnerHTML` XSS risks
""",
    ".ts": """
## TypeScript-Specific Checks
- `any` type abuse — should use `unknown` or proper types
- Unsafe type assertions (`as` without validation)
- Missing `strictNullChecks` handling
- Improper generic constraints
- `@ts-ignore` or `@ts-expect-error` without justification
- Enum vs union type choices
""",
    ".tsx": """
## TypeScript/React-Specific Checks
(Includes all TypeScript checks above, plus:)
- Missing `key` props in lists
- `useEffect` missing dependencies or infinite loop risk
- `useState`/`useCallback`/`useMemo` misuse
- `dangerouslySetInnerHTML` without sanitization
- Component re-render optimization opportunities
- Missing `alt` attributes on images
- Uncontrolled vs controlled input confusion
""",
    ".jsx": """
## React-Specific Checks
- Missing `key` props in lists
- `useEffect` missing dependencies or infinite loop risk
- State updates on unmounted components
- `dangerouslySetInnerHTML` without sanitization
- Component re-render optimization opportunities
- Missing `alt` attributes on images
- PropTypes / type checking gaps
""",
    ".py": """
## Python-Specific Checks
- Bare `except:` clauses — should catch specific exceptions
- Mutable default arguments (`def foo(lst=[])`)
- `is` vs `==` confusion
- Using `assert` for runtime validation (stripped with -O)
- `os.system` or `subprocess` with `shell=True` without input sanitization
- Missing context managers for file/resource operations
- `pickle` deserialization of untrusted data
- F-strings with user input that could leak
- `__del__` misuse
- `async`/`await` in sync context or vice versa
""",
    ".go": """
## Go-Specific Checks
- Unhandled errors (`_ = err` or ignored return)
- Goroutine leaks (missing cancellation/context)
- Mutex copy or lock held during I/O
- `defer` in loops (resource accumulation)
- Slice capacity vs length confusion
- Nil pointer dereference risks
- `interface{}` instead of generics or typed interfaces
""",
    ".java": """
## Java-Specific Checks
- Resource leaks (unclosed streams, connections)
- `==` instead of `.equals()` for object comparison
- Missing `@Override` annotation
- `null` return instead of `Optional`
- Catching `Exception` generically
- Thread-safety issues in shared state
- SQL injection in string concatenation
""",
}


def build_system_prompt(
    categories: list[str] | None = None,
    language_hints: list[str] | None = None,
) -> str:
    """Build the full system prompt with optional language-specific additions.

    Args:
        categories: Review categories to include. All if None.
        language_hints: File extensions of the files being reviewed (e.g., ['.js', '.ts']).

    Returns:
        Complete system prompt string.
    """
    prompt = SYSTEM_PROMPT

    # Add language-specific guidance
    if language_hints:
        seen = set()
        for ext in language_hints:
            ext = ext.lower()
            if ext in LANGUAGE_PROMPTS and ext not in seen:
                prompt += "\n" + LANGUAGE_PROMPTS[ext]
                seen.add(ext)

    return prompt


def build_file_message(
    files: list[dict[str, str]],
    changed_lines: dict[str, list[tuple[int, int]]] | None = None,
) -> str:
    """Build the user message containing files to review.

    Args:
        files: List of dicts with 'path' and 'content' keys.
        changed_lines: Optional dict mapping file path to list of (start, end) line ranges
                       that were changed. Used in diff mode to highlight what to focus on.

    Returns:
        Formatted message string for the API call.
    """
    if not files:
        return "No files to review."

    parts = ["Review the following code file(s):\n"]

    for i, f in enumerate(files, 1):
        path = f["path"]
        content = f["content"]
        ext = PathExtractor.get_extension(path)

        parts.append(f"### File {i}: {path}")
        parts.append(f"```{ext}")

        # If we have changed line info, add annotation
        if changed_lines and path in changed_lines:
            ranges = changed_lines[path]
            range_str = ", ".join(
                f"L{s}-{e}" if s != e else f"L{s}" for s, e in ranges
            )
            parts.append(f"# ⚡ Changed lines: {range_str}")

        parts.append(content)
        parts.append("```\n")

    return "\n".join(parts)


def build_json_schema() -> dict[str, Any]:
    """Build the JSON schema for structured output.

    Used with Claude's tool_use / structured output feature to ensure
    properly formatted findings.

    Returns:
        JSON Schema dict.
    """
    return {
        "type": "object",
        "properties": {
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "file": {
                            "type": "string",
                            "description": "Relative file path",
                        },
                        "line_start": {
                            "type": ["integer", "null"],
                            "description": "First line number (1-indexed), or null if file-wide",
                        },
                        "line_end": {
                            "type": ["integer", "null"],
                            "description": "Last line number (1-indexed), or null if single line",
                        },
                        "severity": {
                            "type": "string",
                            "enum": ["error", "warning", "info", "suggestion"],
                        },
                        "category": {
                            "type": "string",
                            "enum": [
                                "security",
                                "performance",
                                "logic",
                                "maintainability",
                                "style",
                            ],
                        },
                        "title": {
                            "type": "string",
                            "maxLength": 120,
                            "description": "Brief one-line summary",
                        },
                        "description": {
                            "type": "string",
                            "description": "Detailed explanation of the issue",
                        },
                        "suggestion": {
                            "type": "string",
                            "description": "Actionable fix recommendation",
                        },
                        "code_snippet": {
                            "type": ["string", "null"],
                            "description": "The relevant code showing the issue",
                        },
                    },
                    "required": [
                        "file",
                        "severity",
                        "category",
                        "title",
                        "description",
                        "suggestion",
                    ],
                },
            }
        },
        "required": ["findings"],
    }


class PathExtractor:
    """Utility for extracting language info from file paths."""

    @staticmethod
    def get_extension(file_path: str) -> str:
        """Get the file extension without the dot (e.g., 'js', 'py')."""
        ext = file_path.rsplit(".", 1)[-1] if "." in file_path else ""
        # Map common extensions to language identifiers
        ext_map = {
            "js": "javascript",
            "jsx": "javascript",
            "ts": "typescript",
            "tsx": "typescript",
            "mjs": "javascript",
            "cjs": "javascript",
            "py": "python",
            "pyi": "python",
            "go": "go",
            "rs": "rust",
            "java": "java",
            "kt": "kotlin",
            "rb": "ruby",
            "php": "php",
            "swift": "swift",
            "cs": "csharp",
            "sql": "sql",
            "sh": "bash",
            "bash": "bash",
            "yaml": "yaml",
            "yml": "yaml",
            "toml": "toml",
            "html": "html",
            "css": "css",
            "scss": "scss",
        }
        return ext_map.get(ext, ext)

    @staticmethod
    def get_language_hints(file_paths: list[str]) -> list[str]:
        """Extract unique language hints from file paths.

        Returns unique extensions like ['.js', '.py'].
        """
        extensions: set[str] = set()
        for path in file_paths:
            if "." in path:
                ext = "." + path.rsplit(".", 1)[-1].lower()
                # Only include recognized code extensions
                if ext in LANGUAGE_PROMPTS:
                    extensions.add(ext)
        return sorted(extensions)
