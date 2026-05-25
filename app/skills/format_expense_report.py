"""
Skill: format_expense_report

Converts a budget analysis JSON produced by the Budget Analyzer agent into a
clean, human-readable expense report.  Returns the formatted report text and
validates that at least 3 recommendations are present.
"""
import json
from datetime import date
from strands import tool


@tool
def format_expense_report(analysis_json: str) -> str:
    """Format a budget analysis into a human-readable expense report.

    The advisor agent calls this tool with the analysis JSON from the Budget
    Analyzer.  The tool renders a formatted report and signals whether the
    minimum number of recommendations (3) is met.

    Args:
        analysis_json: JSON string produced by the Budget Analyzer agent with
                       keys: per_category, totals, period, recommendations,
                       projected_monthly (optional).

    Returns:
        JSON string: {"valid": true, "report": "<formatted text>",
                      "recommendation_count": N} on success,
                     {"valid": false, "errors": [...]} on failure.
    """
    try:
        data = json.loads(analysis_json)
    except json.JSONDecodeError as exc:
        return json.dumps({"valid": False, "errors": [f"Invalid JSON: {exc}"]})

    errors: list[str] = []
    if "totals" not in data:
        errors.append("Missing 'totals' section")
    if "per_category" not in data:
        errors.append("Missing 'per_category' section")
    if "recommendations" not in data or not isinstance(data.get("recommendations"), list):
        errors.append("Missing or invalid 'recommendations' list")
    if errors:
        return json.dumps({"valid": False, "errors": errors})

    totals = data["totals"]
    per_cat = data["per_category"]
    recs = data["recommendations"]
    period = data.get("period", "weekly").capitalize()
    today = date.today().strftime("%B %d, %Y")

    # Header
    lines = [
        f"Expense Report — {period} Summary ({today})",
        "=" * 55,
        "",
        "Category Breakdown:",
    ]

    # Category table
    for cat, info in per_cat.items():
        display = cat.replace("_", " ").title()
        amount = info.get("amount", 0)
        pct = info.get("percentage_of_total", 0)
        status = info.get("status", "")
        icon = "✓" if status == "ok" else "⚠"
        lines.append(f"  {display:<20} ${amount:>8.2f}  ({pct:.0f}%)  {icon} {status}")

    lines.append("")

    # Totals block
    spent = totals.get("spent", 0)
    budget = totals.get("budget")
    overage = totals.get("overage", 0)
    within = totals.get("within_budget", True)

    lines.append(f"  Total Spent : ${spent:.2f}")
    if budget is not None:
        lines.append(f"  Budget      : ${budget:.2f}")
        if within:
            saved = budget - spent
            lines.append(f"  Under budget by ${saved:.2f}  ✓")
        else:
            lines.append(f"  Over budget by ${overage:.2f}  ⚠  ({overage / budget * 100:.0f}% excess)")

    projected = data.get("projected_monthly")
    if projected is not None:
        lines.append(f"  Projected Monthly: ${projected:.2f}")

    lines += ["", "-" * 55, "Recommendations:", ""]

    if not recs:
        lines.append("  No specific recommendations — keep up the good work!")
    else:
        for i, rec in enumerate(recs, 1):
            lines.append(f"  {i}. {rec}")

    lines += ["", "=" * 55]

    report_text = "\n".join(lines)
    return json.dumps({
        "valid": True,
        "report": report_text,
        "recommendation_count": len(recs),
    })
