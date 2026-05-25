"""
Agent 2: Budget Analyzer Agent

Responsibility: compare the parsed expenses against recommended category limits
and compute a detailed budget analysis.

Strands concepts used:
  - Agent anatomy      : model, system_prompt, tools, state (analysis passed downstream)
  - MCP integration    : filesystem MCP server reads data/expense_categories.json
  - Community tool     : calculator from strands_tools for arithmetic
  - Hook               : LoggingHook tracks every tool call with timestamps + metrics
"""
import json
import os
import pathlib

from mcp import StdioServerParameters
from mcp.client.stdio import stdio_client
from strands import Agent
from strands.models.bedrock import BedrockModel
from strands.tools.mcp import MCPClient

from app.hooks.logging_hook import LoggingHook
from app.observability.logger import get_logger
from app.observability.metrics import emit_metric

logger = get_logger(__name__)

_DATA_DIR = str(pathlib.Path(__file__).parent.parent.parent / "data")

_SYSTEM_PROMPT = """You are a budget analysis specialist within an Expense Advisor system.

You receive parsed expense data (JSON) and must produce a detailed budget analysis.

Workflow:
1. Use the filesystem MCP tool to read the file "expense_categories.json".
   The file is in your allowed directory; access it by its exact name.
2. Use the calculator tool for ALL arithmetic — do not compute numbers in your head.
3. For each expense category:
   a. Look up its recommended budget percentage from expense_categories.json.
   b. Calculate the recommended dollar amount = budget * recommended_pct.
   c. Determine status: "ok" if amount <= recommended, "over" otherwise.
   d. Calculate percentage_of_total = (amount / total_spent) * 100.
4. Compute totals: total spent, overage (max 0), within_budget flag.
5. If period is "weekly", compute projected_monthly = total_spent * (30 / 7).
   If period is "monthly", projected_monthly = total_spent.
6. Return ONLY a JSON object with this exact structure (no prose):
   {
     "per_category": {
       "<category>": {
         "amount": float,
         "recommended": float,
         "status": "ok" | "over",
         "percentage_of_total": float,
         "tip": str
       }
     },
     "totals": {
       "spent": float,
       "budget": float | null,
       "overage": float,
       "within_budget": bool
     },
     "period": str,
     "projected_monthly": float | null,
     "recommendations": []
   }
   Leave "recommendations" as an empty list — the Advisor Agent will populate it.
"""


def _make_model() -> BedrockModel:
    return BedrockModel(
        model_id=os.environ.get("BEDROCK_MODEL_ID", "anthropic.claude-haiku-4-5-20251001-v1:0"),
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )


# Shared hook instance — the workflow reads its metrics after the run.
logging_hook = LoggingHook()


def analyze_budget(parsed_expenses: dict) -> dict:
    """Run the Budget Analyzer agent and return the analysis dict.

    The agent uses the filesystem MCP server to read expense_categories.json
    and the calculator community tool for arithmetic.  The LoggingHook records
    every tool call.

    Args:
        parsed_expenses: Output from the Expense Parser Agent.

    Returns:
        Budget analysis dict ready for the Advisor Agent.
    """
    expenses_json = json.dumps(parsed_expenses, ensure_ascii=False)

    # Import calculator community tool from strands_tools
    try:
        from strands_tools import calculator  # type: ignore
    except ImportError:
        from strands_tools.calculator import calculator  # type: ignore

    # MCP filesystem server gives the agent read access to the data directory
    server_params = StdioServerParameters(
        command="npx",
        args=["-y", "@modelcontextprotocol/server-filesystem", _DATA_DIR],
    )
    mcp_client = MCPClient(lambda: stdio_client(server_params))

    with mcp_client:
        mcp_tools = mcp_client.list_tools_sync()

        agent = Agent(
            model=_make_model(),
            system_prompt=_SYSTEM_PROMPT,
            tools=[calculator, *mcp_tools],
            hooks=[logging_hook],
        )

        logger.info("budget_analyzer_start", extra={"categories": len(parsed_expenses.get("expenses", []))})

        prompt = (
            f"Analyze the following expense data and produce a budget analysis JSON:\n\n"
            f"{expenses_json}"
        )
        response = agent(prompt)
        result_text = str(response)

    analysis = _extract_json(result_text)
    if analysis is None:
        logger.error("budget_analyzer_invalid_output", extra={"raw": result_text[:300]})
        emit_metric("ErrorCount", 1, "Count")
        raise ValueError(f"Budget Analyzer returned non-JSON output: {result_text[:300]}")

    emit_metric("AnalyzerSuccess", 1, "Count")
    logger.info("budget_analyzer_success", extra={"categories": len(analysis.get("per_category", {}))})
    return analysis


def _extract_json(text: str) -> dict | None:
    """Find and parse the first JSON object in a string."""
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass
    return None
