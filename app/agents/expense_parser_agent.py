"""
Agent 1: Expense Parser Agent

Responsibility: convert the user's natural-language expense description into
a validated, canonical JSON structure.

Strands concepts used:
  - Agent anatomy  : model, system_prompt (with steering), tools, state
  - Skill          : extract_expenses — validates the JSON the agent generates
  - Steering       : do not invent amounts; ask for budget if missing
  - Retry          : up to MAX_RETRIES attempts when extract_expenses reports errors
"""
import json
import os

from strands import Agent
from strands.models.bedrock import BedrockModel

from app.skills.extract_expenses import extract_expenses
from app.observability.logger import get_logger
from app.observability.metrics import emit_metric

logger = get_logger(__name__)

MAX_RETRIES = 3

_SYSTEM_PROMPT = """You are an expense parsing specialist within an Expense Advisor system.

Your sole task is to extract structured expense data from the user's natural-language input
and return it as valid JSON by calling the extract_expenses tool.

STEERING INSTRUCTIONS — follow these strictly:
1. NEVER invent amounts, categories, or budget figures that the user did not explicitly state.
2. If the total budget is not mentioned, set "budget" to null and include
   "What is your weekly/monthly budget?" in "clarifying_questions".
3. If no time period is stated, default to "weekly" and include
   "Shall I assume this is your weekly spending?" in "clarifying_questions".
4. Only create expense entries for categories the user explicitly names.
5. Do not merge or split categories — keep them exactly as the user describes.
6. Supported periods: "daily", "weekly", "monthly".

Workflow:
1. Read the user's message carefully.
2. Build a JSON object matching this schema:
   {
     "expenses": [{"category": str, "amount": float, "currency": str}],
     "period": "weekly" | "monthly" | "daily",
     "budget": float | null,
     "currency": "USD",
     "clarifying_questions": []
   }
3. Call extract_expenses(json_text=<your JSON string>) to validate it.
4. If extract_expenses returns {"valid": false, ...}, fix the reported errors and retry.
5. Once extract_expenses returns {"valid": true, ...}, output ONLY the inner "data" object
   as your final response — nothing else, no prose.
"""


def _make_model() -> BedrockModel:
    return BedrockModel(
        model_id=os.environ.get("BEDROCK_MODEL_ID", "anthropic.claude-haiku-4-5-20251001-v1:0"),
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )


def build_parser_agent() -> Agent:
    """Create and return the Expense Parser Agent."""
    return Agent(
        model=_make_model(),
        system_prompt=_SYSTEM_PROMPT,
        tools=[extract_expenses],
    )


def parse_expenses(user_input: str, agent: Agent | None = None) -> dict:
    """Run the parser agent with retry logic on invalid JSON output.

    Args:
        user_input: Raw natural-language expense description from the user.
        agent:      Pre-built agent (reused across retries); created if None.

    Returns:
        Validated expense dict with keys: expenses, period, budget, currency,
        clarifying_questions.

    Raises:
        ValueError: If the agent fails to produce valid JSON after MAX_RETRIES.
    """
    if agent is None:
        agent = build_parser_agent()

    prompt = user_input
    last_result: str = ""

    for attempt in range(MAX_RETRIES):
        logger.info(
            "parser_agent_attempt",
            extra={"attempt": attempt + 1, "max": MAX_RETRIES},
        )

        response = agent(prompt)
        last_result = str(response)

        # Try to extract JSON from the agent's reply (it may wrap it in prose).
        parsed = _try_parse_json(last_result)
        if parsed is not None and "expenses" in parsed:
            emit_metric("ParserSuccess", 1, "Count")
            logger.info("parser_agent_success", extra={"attempt": attempt + 1})
            return parsed

        # Retry with explicit instruction
        if attempt < MAX_RETRIES - 1:
            emit_metric("RetryCount", 1, "Count")
            logger.warning(
                "parser_retry",
                extra={"attempt": attempt + 1, "raw": last_result[:200]},
            )
            prompt = (
                f"{user_input}\n\n"
                f"[System note — attempt {attempt + 2}]: Your previous response did not contain "
                "valid JSON with an 'expenses' array. Call extract_expenses with a properly "
                "formatted JSON string and return only the validated 'data' object."
            )

    raise ValueError(
        f"Expense Parser Agent failed to produce valid JSON after {MAX_RETRIES} attempts. "
        f"Last output: {last_result[:300]}"
    )


def _try_parse_json(text: str) -> dict | None:
    """Try to extract the first JSON object from a string."""
    # Direct parse
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # Find outermost braces
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass

    return None
