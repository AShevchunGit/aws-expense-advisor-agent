"""
Strands Agent Hook — LoggingHook

Subscribes to BeforeToolCallEvent and AfterToolCallEvent in the Strands
agent lifecycle to produce structured log lines and CloudWatch metrics.

Usage:
    hook = LoggingHook()
    agent = Agent(..., hooks=[hook])
    # After the run:
    print(hook.get_metrics())
"""
import time

from strands.hooks import AfterToolCallEvent, BeforeToolCallEvent, HookProvider, HookRegistry

from app.observability.logger import get_logger
from app.observability.metrics import emit_metric

logger = get_logger(__name__)


class LoggingHook(HookProvider):
    """Strands HookProvider that logs every tool call and collects run-level metrics."""

    def __init__(self) -> None:
        self._tool_call_count: int = 0
        self._error_count: int = 0
        self._retry_count: int = 0
        self._start_times: dict[str, float] = {}

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeToolCallEvent, self._on_before)
        registry.add_callback(AfterToolCallEvent, self._on_after)

    def _on_before(self, event: BeforeToolCallEvent) -> None:
        tool_name = event.tool_use.get("name", "unknown")
        self._start_times[tool_name] = time.monotonic()
        logger.info(
            "tool_call_start",
            extra={"tool": tool_name, "tool_input": event.tool_use.get("input")},
        )

    def _on_after(self, event: AfterToolCallEvent) -> None:
        tool_name = event.tool_use.get("name", "unknown")
        elapsed = time.monotonic() - self._start_times.pop(tool_name, time.monotonic())
        self._tool_call_count += 1

        if event.exception:
            self._error_count += 1
            logger.error(
                "tool_call_failed",
                extra={"tool": tool_name, "duration_s": round(elapsed, 3), "error": str(event.exception)},
            )
            emit_metric("ErrorCount", 1, "Count")
        else:
            logger.info(
                "tool_call_success",
                extra={"tool": tool_name, "duration_s": round(elapsed, 3)},
            )

        emit_metric("ToolCallCount", 1, "Count")

    def record_retry(self) -> None:
        """Call this whenever retry logic fires to track retry count."""
        self._retry_count += 1
        emit_metric("RetryCount", 1, "Count")
        logger.warning("retry_triggered", extra={"total_retries": self._retry_count})

    def get_metrics(self) -> dict:
        """Return accumulated run-level metrics."""
        return {
            "tool_calls": self._tool_call_count,
            "errors": self._error_count,
            "retries": self._retry_count,
        }
