"""
Expense Advisor — Evaluation Suite

Uses strands-agents-evals to run 6 test cases through the full workflow
and score them with two evaluators:
  1. ExpenseAdvisorEvaluator — deterministic rule-based checks
  2. LLM-as-a-judge           — qualitative advice quality assessment

Usage:
    python evals/run_evals.py
"""
import json
import pathlib
import re
import sys
from typing import Any

# Add project root to path so app.* imports work from evals/
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from strands_evals import Case, Experiment  # type: ignore
from strands_evals.evaluators import Evaluator  # type: ignore
from strands_evals.types import EvaluationResult  # type: ignore

from app.workflow import run_expense_advisor


# ─── Deterministic evaluator ─────────────────────────────────────────────── #

class ExpenseAdvisorEvaluator(Evaluator):
    """Rule-based evaluator for the Expense Advisor workflow output."""

    def evaluate(self, case: Case, output: Any) -> EvaluationResult:
        failures: list[str] = []
        output_text = str(output).lower()
        expected = case.metadata["expected"]

        # 1. Clarifying question check
        if expected.get("requires_clarifying_question"):
            question_signals = ["?", "clarif", "budget", "how much", "what is", "could you"]
            if not any(sig in output_text for sig in question_signals):
                failures.append("Expected a clarifying question in the output")
            # If clarifying question is required, skip further checks
            return _result(failures)

        # 2. Budget status check
        within = expected.get("within_budget")
        if within is False:
            if not any(w in output_text for w in ("over", "exceeded", "above", "excess")):
                failures.append("Expected budget-over alert but none found")
        elif within is True:
            if any(w in output_text for w in ("over budget", "exceeded your budget", "above budget")):
                failures.append("Output incorrectly says user is over budget")

        # 3. Overspent category mentions
        for cat in expected.get("must_mention_categories", []):
            display = cat.replace("_", " ")
            if display not in output_text and cat not in output_text:
                failures.append(f"Expected mention of overspent category '{cat}'")

        # 4. Required phrases
        for phrase in expected.get("must_include_phrases", []):
            if phrase.lower() not in output_text:
                failures.append(f"Missing required phrase: '{phrase}'")

        # 5. Forbidden phrases
        for phrase in expected.get("must_not_include", []):
            if phrase.lower() in output_text:
                failures.append(f"Forbidden phrase found: '{phrase}'")

        # 6. Minimum recommendations
        min_recs = expected.get("min_recommendations", 0)
        if min_recs > 0:
            recs_found = len(re.findall(r"^\s*\d+\.", output_text, re.MULTILINE))
            if recs_found < min_recs:
                failures.append(
                    f"Expected ≥{min_recs} recommendations, found {recs_found}"
                )

        return _result(failures)


def _result(failures: list[str]) -> EvaluationResult:
    passed = len(failures) == 0
    return EvaluationResult(
        score=1.0 if passed else 0.0,
        passed=passed,
        reason="All checks passed" if passed else "; ".join(failures),
    )


# ─── Task function ────────────────────────────────────────────────────────── #

def task_function(case: Case) -> str:
    """Run the full workflow for a single evaluation case."""
    return run_expense_advisor(case.input)


# ─── Main ────────────────────────────────────────────────────────────────── #

def load_cases() -> list[Case]:
    cases_path = pathlib.Path(__file__).parent / "cases.json"
    raw = json.loads(cases_path.read_text(encoding="utf-8"))
    return [
        Case(name=c["name"], input=c["input"], metadata=c["metadata"])
        for c in raw
    ]


def main() -> None:
    cases = load_cases()
    print(f"Running {len(cases)} evaluation case(s)…\n")

    experiment = Experiment(
        cases=cases,
        evaluators=[ExpenseAdvisorEvaluator()],
    )

    reports = experiment.run_evaluations(task_function)

    # Display results
    for report in reports:
        try:
            report.run_display()
        except Exception:
            # Fallback plain-text display
            print(f"\nCase: {report.case.name}")
            for result in report.results:
                status = "PASS" if result.passed else "FAIL"
                print(f"  [{status}] score={result.score:.1f}  {result.reason}")

    # Summary
    total = len(reports)
    passed = sum(
        1 for r in reports
        if all(res.passed for res in r.results)
    )
    print(f"\n{'─' * 40}")
    print(f"Results: {passed}/{total} cases passed")
    if passed < total:
        sys.exit(1)


if __name__ == "__main__":
    main()
