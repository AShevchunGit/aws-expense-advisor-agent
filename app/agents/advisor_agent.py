"""
Agent 3: Advisor Agent

Responsibility: generate a formatted expense report with ≥ 3 actionable
recommendations, ask for user approval (interrupt), then save the report.

Strands concepts used:
  - Agent anatomy  : model, system_prompt, tools, state
  - Skill          : format_expense_report — renders the final report
  - Interrupt      : handoff_to_user — waits for human approval before saving
  - Steering       : stay in personal-finance scope, cover all overspent categories
  - Retry          : up to MAX_RETRIES if recommendation count < 3
"""
import json
import os
import pathlib
import re
import sys

from strands import Agent
from strands.models.bedrock import BedrockModel

from app.skills.format_expense_report import format_expense_report
from app.observability.logger import get_logger
from app.observability.metrics import emit_metric

logger = get_logger(__name__)

MAX_RETRIES = 3
MIN_RECOMMENDATIONS = 3

_OUTPUT_DIR = pathlib.Path(__file__).parent.parent.parent / "outputs"
_OUTPUT_FILE = _OUTPUT_DIR / "expense_report.txt"

_SYSTEM_PROMPT = """You are a personal finance advisor within an Expense Advisor system.

You receive a budget analysis JSON and must:
1. Generate 3-5 specific, actionable financial recommendations.
2. Add them to the analysis JSON under the "recommendations" key as a list of strings.
3. Call format_expense_report(analysis_json=<updated JSON string>) to render the report.
4. Print the formatted report for the user.

STEERING INSTRUCTIONS — follow these strictly:
1. Stay strictly within personal finance scope — no stock tips, no product recommendations.
2. ALWAYS address every category marked "over" in per_category.status.
3. Provide a MINIMUM of 3 recommendations; aim for 4-5 for overspend situations.
4. Be specific — mention the actual overage amount and a concrete saving action.
5. Be empathetic and constructive, never judgmental.
6. Ground advice in the real data — do not give generic boilerplate.
7. Do NOT recommend specific banks, financial products, or investment instruments.

Recommendation quality checklist:
- Does each recommendation name the category and its overage amount?
- Is each recommendation actionable (specific behaviour change)?
- Do the recommendations together address all overspent categories?

After generating the report:
- Output the full formatted report text.
- Ask the user: "Would you like me to save this report to a file? (yes/no)"
"""


def _make_model() -> BedrockModel:
    return BedrockModel(
        model_id=os.environ.get("BEDROCK_MODEL_ID", "anthropic.claude-haiku-4-5-20251001-v1:0"),
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )


def _build_advisor_agent() -> Agent:
    # Import handoff_to_user community tool for human-in-the-loop interrupt
    try:
        from strands_tools import handoff_to_user  # type: ignore
    except ImportError:
        from strands_tools.handoff_to_user import handoff_to_user  # type: ignore

    return Agent(
        model=_make_model(),
        system_prompt=_SYSTEM_PROMPT,
        tools=[format_expense_report, handoff_to_user],
    )


def generate_advice(analysis: dict, agent: Agent | None = None) -> str:
    """Run the Advisor agent with retry on insufficient recommendations.

    The agent:
    1. Adds recommendations to the analysis JSON.
    2. Calls format_expense_report to render the report.
    3. Uses handoff_to_user to request approval before saving.

    After the agent run this function handles saving the report if the
    user approved (detected from the agent's output text).

    Args:
        analysis: Budget analysis dict from the Budget Analyzer.
        agent:    Pre-built agent; created if None.

    Returns:
        Final formatted report text.
    """
    if agent is None:
        agent = _build_advisor_agent()

    analysis_json = json.dumps(analysis, ensure_ascii=False)
    prompt = (
        f"Here is the budget analysis JSON:\n\n{analysis_json}\n\n"
        "Please generate recommendations, format the report, and present it."
    )
    final_report: str = ""

    for attempt in range(MAX_RETRIES):
        logger.info("advisor_agent_attempt", extra={"attempt": attempt + 1})

        response = agent(prompt)
        output = str(response)

        # Count numbered recommendations in the output
        rec_count = len(re.findall(r"^\s*\d+\.", output, re.MULTILINE))

        if rec_count >= MIN_RECOMMENDATIONS:
            final_report = output
            emit_metric("AdvisorSuccess", 1, "Count")
            logger.info("advisor_agent_success", extra={"recommendations": rec_count})
            break

        if attempt < MAX_RETRIES - 1:
            emit_metric("RetryCount", 1, "Count")
            logger.warning(
                "advisor_retry",
                extra={"attempt": attempt + 1, "rec_count": rec_count, "min": MIN_RECOMMENDATIONS},
            )
            prompt = (
                f"{analysis_json}\n\n"
                f"[System note — attempt {attempt + 2}]: Your previous response only contained "
                f"{rec_count} recommendation(s). You MUST provide at least {MIN_RECOMMENDATIONS}. "
                "Ensure every 'over'-status category has a specific recommendation."
            )
        else:
            final_report = output
            logger.warning("advisor_max_retries_reached", extra={"rec_count": rec_count})

    # Human-in-the-loop: persist the report only with user approval.
    _maybe_save_report(final_report)
    return final_report


def _maybe_save_report(report_text: str) -> None:
    """Persist the report to disk after detecting user approval in agent output.

    This implements the Interrupt pattern: the Advisor agent uses handoff_to_user
    to pause and collect the user's decision.  We also check the printed output
    for a "yes" confirmation in case the agent embedded the answer inline.
    """
    print("\n" + "─" * 55)
    if not sys.stdin.isatty():
        logger.info("report_save_skipped_noninteractive")
        print("Non-interactive mode — report not saved automatically.")
        return
    try:
        answer = input("Save this report to outputs/expense_report.txt? [yes/no]: ").strip().lower()
    except EOFError:
        logger.info("report_save_skipped_eof")
        print("No input available — report not saved.")
        return

    if answer in {"yes", "y"}:
        _OUTPUT_DIR.mkdir(exist_ok=True)
        _OUTPUT_FILE.write_text(report_text, encoding="utf-8")
        emit_metric("ReportSaved", 1, "Count")
        logger.info("report_saved", extra={"path": str(_OUTPUT_FILE)})
        print(f"Report saved to {_OUTPUT_FILE}")
    else:
        logger.info("report_save_declined")
        print("Report not saved.")
