"""
Skill: extract_expenses

Validates and normalizes expense JSON extracted by the parser agent.
The agent (LLM) does the natural-language understanding; this tool enforces
the canonical schema and returns structured errors so the agent can retry.
"""
import json
from strands import tool


@tool
def extract_expenses(json_text: str) -> str:
    """Validate and normalize expense data JSON produced by the parser agent.

    The agent should call this tool after extracting expenses from user input,
    passing the JSON it generated.  The tool enforces the schema and returns
    either a validated payload or a list of errors to trigger a retry.

    Args:
        json_text: JSON string with keys: expenses (list), period (str),
                   budget (float|null), currency (str), clarifying_questions (list).

    Returns:
        JSON string: {"valid": true, "data": {...}} on success,
                     {"valid": false, "errors": [...]} on failure.
    """
    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        return json.dumps({"valid": False, "errors": [f"Invalid JSON: {exc}"]})

    errors: list[str] = []

    # Validate expenses array
    expenses = data.get("expenses")
    if not isinstance(expenses, list):
        errors.append("'expenses' must be a list")
    else:
        for i, exp in enumerate(expenses):
            if not isinstance(exp, dict):
                errors.append(f"expenses[{i}] must be an object")
                continue
            if not isinstance(exp.get("category"), str) or not exp["category"].strip():
                errors.append(f"expenses[{i}]: missing or empty 'category'")
            amount = exp.get("amount")
            if not isinstance(amount, (int, float)) or amount < 0:
                errors.append(f"expenses[{i}]: 'amount' must be a non-negative number")

    # Validate / default period
    valid_periods = {"daily", "weekly", "monthly"}
    period = data.get("period", "weekly")
    if period not in valid_periods:
        errors.append(f"'period' must be one of {valid_periods}, got '{period}'")

    # budget may be null
    budget = data.get("budget")
    if budget is not None and not isinstance(budget, (int, float)):
        errors.append("'budget' must be a number or null")

    if errors:
        return json.dumps({"valid": False, "errors": errors})

    # Normalize
    normalized = {
        "expenses": [
            {
                "category": exp["category"].strip().lower().replace(" ", "_"),
                "amount": float(exp["amount"]),
                "currency": exp.get("currency", data.get("currency", "USD")).upper(),
            }
            for exp in expenses
        ],
        "period": period,
        "budget": float(budget) if budget is not None else None,
        "currency": data.get("currency", "USD").upper(),
        "clarifying_questions": data.get("clarifying_questions", []),
    }
    return json.dumps({"valid": True, "data": normalized})
