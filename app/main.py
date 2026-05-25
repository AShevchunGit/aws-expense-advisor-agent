"""
Expense Advisor — CLI Entry Point

Usage:
    python -m app.main
    python -m app.main --input "I spent $150 on groceries and $200 on dining out. Budget $350."

The script runs the full 3-agent workflow and prints an observability summary
(tool calls, retries, errors, execution time) at the end.
"""
import argparse
import sys
import time

from app.workflow import run_expense_advisor
from app.agents.budget_analyzer_agent import logging_hook
from app.observability.logger import get_logger
from app.observability.metrics import emit_metric

logger = get_logger(__name__)

_EXAMPLE_INPUT = (
    "I spent $150 on groceries, $50 on gas, $200 on dining out, "
    "and $80 on entertainment this week. My weekly budget is $350."
)

_BANNER = """
╔══════════════════════════════════════════╗
║       Expense Advisor  (Strands)         ║
║  Powered by AWS Bedrock + Claude 3.5     ║
╚══════════════════════════════════════════╝
"""


def _get_user_input(args: argparse.Namespace) -> str:
    if args.input:
        return args.input
    if not sys.stdin.isatty():
        return sys.stdin.read().strip()
    print(_BANNER)
    print("Describe your expenses and budget in plain language.")
    print(f"Example: {_EXAMPLE_INPUT}\n")
    text = input("Your expenses: ").strip()
    if not text:
        print("No input provided. Using example input.")
        return _EXAMPLE_INPUT
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="Expense Advisor Agent (Strands)")
    parser.add_argument("--input", "-i", type=str, help="Expense description (skips interactive prompt)")
    args = parser.parse_args()

    user_input = _get_user_input(args)

    print("\nRunning Expense Advisor workflow…\n")
    start = time.monotonic()

    try:
        report = run_expense_advisor(user_input)
    except Exception as exc:
        logger.error("workflow_error", extra={"error": str(exc)})
        emit_metric("ErrorCount", 1, "Count")
        print(f"\nError: {exc}", file=sys.stderr)
        sys.exit(1)

    elapsed_ms = (time.monotonic() - start) * 1000
    metrics = logging_hook.get_metrics()

    print("\n" + "─" * 55)
    print("Observability Summary")
    print("─" * 55)
    print(f"  Execution time : {elapsed_ms:.0f} ms")
    print(f"  Tool calls     : {metrics['tool_calls']}")
    print(f"  Retries        : {metrics['retries']}")
    print(f"  Errors         : {metrics['errors']}")
    print("─" * 55 + "\n")


if __name__ == "__main__":
    main()
