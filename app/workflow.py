"""
Expense Advisor — Multi-Agent Workflow

Implements the Strands Workflow pattern (sequential pipeline):

    Parse → Analyze → Advise

Each step is handled by a dedicated agent.  Outputs are passed as inputs to
the next agent.  The workflow records wall-clock execution time and emits a
CloudWatch metric on completion.

Strands multi-agent pattern: Workflow
  - Deterministic, sequential execution
  - Typed handoffs: NL text → JSON dict → JSON dict → formatted report
  - Each agent is independently replaceable
"""
import time

from app.agents.expense_parser_agent import parse_expenses
from app.agents.budget_analyzer_agent import analyze_budget, logging_hook
from app.agents.advisor_agent import generate_advice
from app.observability.logger import get_logger
from app.observability.metrics import emit_metric

logger = get_logger(__name__)


def run_expense_advisor(user_input: str) -> str:
    """Execute the full 3-agent Expense Advisor workflow.

    Workflow pattern (Strands sequential pipeline):
        [Agent 1] Expense Parser  → structured JSON
        [Agent 2] Budget Analyzer → analysis JSON
        [Agent 3] Advisor         → formatted report + file save

    Args:
        user_input: Natural-language expense description from the user.

    Returns:
        Final formatted expense report as a string.
    """
    start_time = time.monotonic()
    logger.info("workflow_start", extra={"input_length": len(user_input)})

    # ── Step 1: Parse ────────────────────────────────────────────────── #
    logger.info("workflow_step", extra={"step": 1, "agent": "ExpenseParser"})
    parsed = parse_expenses(user_input)
    logger.info(
        "workflow_step_complete",
        extra={"step": 1, "expense_count": len(parsed.get("expenses", []))},
    )

    # ── Step 2: Analyze ──────────────────────────────────────────────── #
    logger.info("workflow_step", extra={"step": 2, "agent": "BudgetAnalyzer"})
    analysis = analyze_budget(parsed)
    overspent = [
        cat for cat, info in analysis.get("per_category", {}).items()
        if info.get("status") == "over"
    ]
    logger.info(
        "workflow_step_complete",
        extra={"step": 2, "overspent_categories": overspent},
    )

    # ── Step 3: Advise ───────────────────────────────────────────────── #
    logger.info("workflow_step", extra={"step": 3, "agent": "Advisor"})
    report = generate_advice(analysis)
    logger.info("workflow_step_complete", extra={"step": 3, "report_length": len(report)})

    # ── Observability summary ────────────────────────────────────────── #
    elapsed_ms = (time.monotonic() - start_time) * 1000
    hook_metrics = logging_hook.get_metrics()

    emit_metric("ExecutionTimeMs", elapsed_ms, "Milliseconds")

    logger.info(
        "workflow_complete",
        extra={
            "elapsed_ms": round(elapsed_ms, 1),
            **hook_metrics,
        },
    )

    return report
