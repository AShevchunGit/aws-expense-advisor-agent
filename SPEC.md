# Expense Advisor — Technical Specification

## 1. System Overview

**Domain:** Personal finance expense tracking and advisory  
**Framework:** AWS Strands Agents SDK (`strands-agents`)  
**Model:** Amazon Bedrock — `anthropic.claude-3-haiku-20240307-v1:0`  
**Multi-agent pattern:** Workflow (sequential pipeline)

The system accepts a natural-language expense description, parses it into structured data, analyses it against recommended budget limits, and produces an actionable financial report.

---

## 2. Data Schemas

### 2.1 Parsed Expense (Agent 1 output)

```json
{
  "expenses": [
    {"category": "groceries", "amount": 150.0, "currency": "USD"},
    {"category": "dining_out", "amount": 200.0, "currency": "USD"}
  ],
  "period": "weekly",
  "budget": 350.0,
  "currency": "USD",
  "clarifying_questions": []
}
```

| Field | Type | Description |
|-------|------|-------------|
| `expenses` | array | Individual expense items |
| `expenses[].category` | string | Normalised snake_case category name |
| `expenses[].amount` | float | Non-negative amount |
| `expenses[].currency` | string | ISO 4217 currency code |
| `period` | string | `daily` / `weekly` / `monthly` |
| `budget` | float \| null | Total budget for the period; null if not stated |
| `currency` | string | Default currency for the session |
| `clarifying_questions` | string[] | Questions the agent needs answered |

### 2.2 Budget Analysis (Agent 2 output)

```json
{
  "per_category": {
    "groceries": {
      "amount": 150.0,
      "recommended": 105.0,
      "status": "over",
      "percentage_of_total": 31.3,
      "tip": "Plan meals weekly..."
    }
  },
  "totals": {
    "spent": 480.0,
    "budget": 350.0,
    "overage": 130.0,
    "within_budget": false
  },
  "period": "weekly",
  "projected_monthly": 2057.14,
  "recommendations": []
}
```

### 2.3 Expense Categories Data File (`data/expense_categories.json`)

```json
{
  "recommended_weekly_budget_percentages": {
    "groceries": 0.30,
    "dining_out": 0.15,
    "gas": 0.10,
    ...
  },
  "category_tips": { ... },
  "budget_categories": [ ... ]
}
```

---

## 3. Agent Specifications

### 3.1 Agent 1 — Expense Parser Agent

**File:** `app/agents/expense_parser_agent.py`

| Property | Value |
|----------|-------|
| Model | BedrockModel (Claude 3.5 Sonnet) |
| Skill | `extract_expenses` |
| Retry condition | `extract_expenses` returns `{"valid": false}` |
| Max retries | 3 |

**System prompt steering rules:**
1. Never invent amounts, categories, or budgets not in user input.
2. Set `budget = null` and add clarifying question if budget not stated.
3. Default to `period = "weekly"` if not specified; add clarifying question.
4. Only create entries for categories the user explicitly names.

**Retry prompt injection (attempt N+1):**
```
[System note — attempt N]: Your previous response did not contain valid JSON
with an 'expenses' array. Call extract_expenses with a properly formatted JSON
string and return only the validated 'data' object.
```

---

### 3.2 Agent 2 — Budget Analyzer Agent

**File:** `app/agents/budget_analyzer_agent.py`

| Property | Value |
|----------|-------|
| Model | BedrockModel (Claude 3.5 Sonnet) |
| MCP server | `@modelcontextprotocol/server-filesystem` (reads `./data`) |
| Community tool | `calculator` from `strands_tools` |
| Hook | `LoggingHook` (BeforeToolCall + AfterToolCall) |

**MCP connection:**
```python
MCPClient(["npx", "-y", "@modelcontextprotocol/server-filesystem", DATA_DIR])
```

**Workflow (agent internal):**
1. Read `expense_categories.json` via filesystem MCP.
2. Use `calculator` for all arithmetic (totals, percentages, projections).
3. Return analysis JSON with `recommendations: []` (populated by Agent 3).

---

### 3.3 Agent 3 — Advisor Agent

**File:** `app/agents/advisor_agent.py`

| Property | Value |
|----------|-------|
| Model | BedrockModel (Claude 3.5 Sonnet) |
| Skill | `format_expense_report` |
| Community tool | `handoff_to_user` from `strands_tools` |
| Retry condition | Recommendation count < 3 |
| Max retries | 3 |

**System prompt steering rules:**
1. Stay within personal finance scope.
2. Address every category with `status == "over"`.
3. Minimum 3 recommendations; aim for 4-5 on overspend.
4. Be specific: name the category, actual overage, concrete action.
5. No recommendations for specific financial products or investments.

**Interrupt (human-in-the-loop):**  
Agent calls `handoff_to_user` before saving the report. The application layer also prompts via `input()` for robustness in non-interactive environments.

**Retry condition check:**
```python
rec_count = len(re.findall(r"^\s*\d+\.", output, re.MULTILINE))
if rec_count < MIN_RECOMMENDATIONS:   # MIN_RECOMMENDATIONS = 3
    # retry with explicit count requirement
```

---

## 4. Skills

### 4.1 `extract_expenses`

**File:** `app/skills/extract_expenses.py`  
**Decorator:** `@tool`

```python
def extract_expenses(json_text: str) -> str:
    """Validate and normalize expense data JSON."""
```

**Validation rules:**
- `expenses` must be a list of objects
- Each expense: `category` (non-empty str), `amount` (non-negative float)
- `period` must be one of `{daily, weekly, monthly}`
- `budget` must be float or null

**Returns:** `{"valid": true, "data": {...}}` or `{"valid": false, "errors": [...]}`

### 4.2 `format_expense_report`

**File:** `app/skills/format_expense_report.py`  
**Decorator:** `@tool`

```python
def format_expense_report(analysis_json: str) -> str:
    """Format a budget analysis into a human-readable expense report."""
```

**Required input fields:** `totals`, `per_category`, `recommendations`

**Returns:** `{"valid": true, "report": "<text>", "recommendation_count": N}`

---

## 5. Hooks

**File:** `app/hooks/logging_hook.py`

```python
class LoggingHook:
    def __call__(self, event: Any, **kwargs: Any) -> None: ...
    def before_tool_call(self, event: Any) -> None: ...
    def after_tool_call(self, event: Any) -> None: ...
    def record_retry(self) -> None: ...
    def get_metrics(self) -> dict: ...
```

**Events handled:**
| Event type | Handler | Action |
|------------|---------|--------|
| `BeforeToolCallEvent` | `_on_before` | Log tool name + args; start timer |
| `AfterToolCallEvent` | `_on_after` | Log result, duration; emit CloudWatch `ToolCallCount` |
| Error in after | `_on_after` | Log error; emit CloudWatch `ErrorCount` |
| Retry | `record_retry` | Emit CloudWatch `RetryCount`; log warning |

---

## 6. Observability

### 6.1 Structured Logging (`app/observability/logger.py`)

Every log record is emitted as a single JSON line to stdout:
```json
{"ts": "2026-05-15T10:23:01Z", "level": "INFO", "logger": "app.hooks.logging_hook", "msg": "tool_call_success", "tool": "calculator", "duration_s": 0.412}
```

### 6.2 CloudWatch Metrics (`app/observability/metrics.py`)

| Metric | Unit | Emitted when |
|--------|------|-------------|
| `ToolCallCount` | Count | After each tool call completes |
| `RetryCount` | Count | Each retry attempt |
| `ErrorCount` | Count | Tool call error or workflow error |
| `ExecutionTimeMs` | Milliseconds | Workflow completes |
| `ParserSuccess` | Count | Parser produces valid JSON |
| `AnalyzerSuccess` | Count | Analyzer produces valid JSON |
| `AdvisorSuccess` | Count | Advisor produces ≥3 recommendations |
| `ReportSaved` | Count | User approves report save |

Namespace: `ExpenseAdvisor`  
Fallback: if AWS credentials unavailable, metrics are logged locally.

---

## 7. Multi-Agent Workflow

**File:** `app/workflow.py`

```
run_expense_advisor(user_input: str) -> str
    │
    ├─ parse_expenses(user_input)        → dict   [Agent 1]
    │
    ├─ analyze_budget(parsed)            → dict   [Agent 2]
    │
    └─ generate_advice(analysis)         → str    [Agent 3]
```

The **Workflow** pattern ensures:
- Deterministic, sequential execution
- Typed handoffs between agents
- Centralized timing and metric emission
- No agent runs unless the previous one succeeds

---

## 8. Evaluation Methodology

**Framework:** `strands-agents-evals`

**Evaluator:** `ExpenseAdvisorEvaluator(Evaluator)`

| Check | Condition |
|-------|-----------|
| Clarifying question present | When `requires_clarifying_question: true` |
| Budget alert in output | When `within_budget: false` |
| No false budget alert | When `within_budget: true` |
| Overspent categories mentioned | Each category in `must_mention_categories` |
| Required phrases | Each phrase in `must_include_phrases` |
| Forbidden content absent | Each phrase in `must_not_include` |
| Recommendation count | `≥ min_recommendations` |

**Scoring:** 1.0 (all pass) / 0.0 (any failure)

**Test cases:** 6 cases covering overspend, under-budget, single-category, missing-budget, vague-input, and monthly scenarios.

---

## 9. Dependencies

```
strands-agents>=0.1.0        # Core SDK: Agent, tool, BedrockModel
strands-agents-tools>=0.1.0  # Community tools: calculator, handoff_to_user
strands-agents-evals>=0.1.0  # Evaluation framework: Case, Experiment, Evaluator
boto3>=1.34.0                # AWS SDK: Bedrock invocation, CloudWatch metrics
```

External runtime:
- `npx @modelcontextprotocol/server-filesystem` — MCP filesystem server (Node.js)
