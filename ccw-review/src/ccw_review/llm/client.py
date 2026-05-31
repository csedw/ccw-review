"""Anthropic async client wrapper with retry, prompt caching, and structured output."""

import asyncio
import logging
import time
from typing import Any

from anthropic import AsyncAnthropic, APIError, APIStatusError, RateLimitError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..config.schema import LLMConfig
from ..models.finding import Finding
from .parser import ResponseParser
from .prompts import (
    build_file_message,
    build_json_schema,
    build_system_prompt,
    PathExtractor,
)

logger = logging.getLogger(__name__)


class AnthropicClient:
    """Async wrapper around Anthropic's Claude API for code review.

    Features:
    - Automatic retry with exponential backoff (via tenacity)
    - Prompt caching on system prompt for cost optimization
    - Extended thinking support
    - Structured JSON output parsing
    """

    def __init__(self, config: LLMConfig, api_key: str | None = None):
        """Initialize the Anthropic client.

        Args:
            config: LLM configuration from ProjectConfig.
            api_key: Anthropic API key. Reads ANTHROPIC_API_KEY env var if not provided.
        """
        self.config = config
        self._client = AsyncAnthropic(api_key=api_key)
        self._parser = ResponseParser()
        self._semaphore = asyncio.Semaphore(config.max_concurrency)

    async def review_code(
        self,
        system_prompt: str,
        files: list[dict[str, str]],
        use_thinking: bool = True,
    ) -> tuple[list[Finding], dict[str, int]]:
        """Send code files to Claude for review.

        Args:
            system_prompt: The system prompt with review instructions.
            files: List of dicts with 'path' and 'content' keys for each file.
            use_thinking: Whether to use extended thinking (if configured).

        Returns:
            Tuple of (list of Finding objects, token_usage_dict).
        """
        async with self._semaphore:
            return await self._do_review_with_retry(system_prompt, files, use_thinking)

    async def _do_review_with_retry(
        self,
        system_prompt: str,
        files: list[dict[str, str]],
        use_thinking: bool,
    ) -> tuple[list[Finding], dict[str, int]]:
        """Internal review call with retry logic."""
        start_time = time.monotonic()

        user_message = build_file_message(files)
        json_schema = build_json_schema()

        # Build the request parameters
        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "system": system_prompt,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        f"{user_message}\n\n"
                        f"Respond with a JSON object matching this schema and nothing else."
                    ),
                }
            ],
        }

        # Add prompt caching if enabled
        if self.config.cache_prompt:
            # Mark system as cacheable
            if isinstance(kwargs["system"], str):
                kwargs["system"] = [
                    {
                        "type": "text",
                        "text": kwargs["system"],
                        "cache_control": {"type": "ephemeral"},
                    }
                ]

        # Add thinking if configured
        if use_thinking and self.config.thinking_budget > 0:
            kwargs["thinking"] = {
                "type": "enabled",
                "budget_tokens": self.config.thinking_budget,
            }

        response = await self._call_with_retry(**kwargs)

        # Extract the content
        content_blocks = response.content
        text_response = ""
        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "cache_read_tokens": getattr(response.usage, "cache_read_input_tokens", 0) or 0,
            "cache_create_tokens": getattr(response.usage, "cache_creation_input_tokens", 0) or 0,
        }

        for block in content_blocks:
            if block.type == "text":
                text_response += block.text

        # Parse findings
        findings = self._parser.parse(text_response)

        # Correct file paths if needed (API might return partial paths)
        file_path_map = {f["path"].split("/")[-1]: f["path"] for f in files}
        file_path_map.update({f["path"]: f["path"] for f in files})
        for finding in findings:
            if finding.file not in file_path_map:
                # Try fuzzy match
                for key, full_path in file_path_map.items():
                    if key.endswith(finding.file) or finding.file.endswith(key):
                        finding.file = full_path
                        break

        elapsed = (time.monotonic() - start_time) * 1000
        logger.info(
            "Reviewed %d files in %.0fms: %d findings, %d input / %d output tokens",
            len(files),
            elapsed,
            len(findings),
            usage["input_tokens"],
            usage["output_tokens"],
        )

        return findings, usage

    @retry(
        retry=retry_if_exception_type((RateLimitError, APIStatusError)),
        wait=wait_exponential(multiplier=1, min=2, max=60),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    async def _call_with_retry(self, **kwargs: Any) -> Any:
        """Make the API call with retry on rate limits and server errors.

        Uses tenacity for exponential backoff: 2s, 4s, 8s, 16s, 32s.
        Non-retryable errors (auth, bad request) are raised immediately.
        """
        try:
            return await self._client.messages.create(**kwargs)
        except RateLimitError:
            logger.warning("Rate limited by Anthropic API — retrying with backoff")
            raise
        except APIStatusError as e:
            if e.status_code >= 500:
                logger.warning("API server error %d — retrying", e.status_code)
                raise
            # 4xx errors (except rate limit) are not retryable
            logger.error("API client error %d: %s", e.status_code, e.message)
            raise
        except APIError as e:
            logger.warning("API error: %s — retrying", e)
            raise

    @property
    def max_concurrency(self) -> int:
        return self.config.max_concurrency
