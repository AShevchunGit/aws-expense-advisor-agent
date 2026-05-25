"""
CloudWatch metrics emitter for the Expense Advisor agent system.

Sends custom metrics to the 'ExpenseAdvisor' namespace.
Falls back to a local log line if AWS credentials are unavailable.
"""
import os
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

_NAMESPACE = "ExpenseAdvisor"
_REGION = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")

# boto3 client — lazily initialised so that missing credentials only fail
# when metrics are actually emitted, not on import.
_cloudwatch = None


def _get_client():
    global _cloudwatch
    if _cloudwatch is None:
        import boto3  # type: ignore
        _cloudwatch = boto3.client("cloudwatch", region_name=_REGION)
    return _cloudwatch


def emit_metric(name: str, value: float, unit: str = "Count") -> None:
    """Publish a single metric data-point to CloudWatch.

    Args:
        name:  Metric name, e.g. "ToolCallCount".
        value: Numeric value for the data-point.
        unit:  CloudWatch unit string (Count, Milliseconds, Bytes, …).
    """
    try:
        client = _get_client()
        client.put_metric_data(
            Namespace=_NAMESPACE,
            MetricData=[
                {
                    "MetricName": name,
                    "Value": value,
                    "Unit": unit,
                    "Timestamp": datetime.now(timezone.utc),
                }
            ],
        )
        logger.debug("metric_emitted", extra={"metric": name, "value": value, "unit": unit})
    except Exception as exc:
        # Graceful fallback: log locally so the app still runs without AWS creds.
        logger.warning(
            "metric_emit_failed",
            extra={"metric": name, "value": value, "reason": str(exc)},
        )
