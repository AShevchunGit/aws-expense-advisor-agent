# Expense Advisor Agent

A multi-agent personal finance assistant built with **AWS Strands Agents** and the **Anthropic API** (Claude 3 Haiku — cheapest Claude model).

The system accepts a natural-language description of weekly or monthly expenses, analyses spending against recommended budget limits, and produces an actionable financial report — optionally saved to disk after user approval.

---

## Architecture

**Multi-agent pattern:** Workflow (sequential pipeline — Parse → Analyze → Advise)

```mermaid
flowchart TD
    U([👤 User Input\nnatural language]) --> P

    subgraph P["Agent 1 — Expense Parser"]
        P1[🔧 Skill: extract_expenses]
        P2[🔁 Retry up to 3× on invalid JSON]
        P3[🧭 Steering: no invented amounts]
    end

    P -->|structured JSON\n expenses + budget| A

    subgraph A["Agent 2 — Budget Analyzer"]
        A1[📁 MCP filesystem\nreads expense_categories.json]
        A2[🔧 Community tool: calculator]
        A3[🪝 Hook: LoggingHook]
    end

    A -->|analysis JSON\n per-category status + overage| V

    subgraph V["Agent 3 — Advisor"]
        V1[🔧 Skill: format_expense_report]
        V2[✋ Interrupt: handoff_to_user]
        V3[🔁 Retry up to 3× if < 3 recommendations]
    end

    V --> R([📄 Formatted Expense Report\nprinted to terminal])
    V2 -->|user approves| S([💾 outputs/expense_report.txt])

    style P fill:#dbeafe,stroke:#3b82f6
    style A fill:#dcfce7,stroke:#22c55e
    style V fill:#fef9c3,stroke:#eab308
```

---

## Prerequisites

| Requirement | Version |
|-------------|---------|
| Python | ≥ 3.11 |
| Node.js | ≥ 18 (for MCP filesystem server) |
| Anthropic API key | Free at console.anthropic.com (new accounts get $5 credit) |

### Anthropic API Setup

1. Sign up at **console.anthropic.com** (free, no credit card required for the $5 trial credit).
2. Go to **API Keys** → create a new key.
3. Set the environment variable:
   ```bash
   export ANTHROPIC_API_KEY=sk-ant-...
   ```

---

## Setup

```bash
# 1. Clone / navigate to the project
cd task2/

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. Install the MCP filesystem server (one-time, requires Node.js)
npx -y @modelcontextprotocol/server-filesystem --help
```

### Optional environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `AWS_DEFAULT_REGION` | `us-east-1` | Bedrock region |
| `BEDROCK_MODEL_ID` | `anthropic.claude-3-haiku-20240307-v1:0` | Bedrock model |

---

## Run

```bash
# Interactive mode (prompts for input)
python -m app.main

# Non-interactive (pass input directly)
python -m app.main --input "I spent \$150 on groceries, \$200 on dining out, \$80 on entertainment. Budget \$350/week."
```

**Example session:**

```
╔══════════════════════════════════════════╗
║       Expense Advisor  (Strands)         ║
║  Powered by AWS Bedrock + Claude 3.5 Haiku ║
╚══════════════════════════════════════════╝

Describe your expenses and budget in plain language.

Your expenses: I spent $150 on groceries, $50 on gas, $200 on dining out, and $80 on entertainment this week. My weekly budget is $350.

Running Expense Advisor workflow…

[agent output and formatted report]

Save this report to outputs/expense_report.txt? [yes/no]: yes
Report saved to outputs/expense_report.txt

─────────────────────────────────────────────────────
Observability Summary
─────────────────────────────────────────────────────
  Execution time : 8 400 ms
  Tool calls     : 7
  Retries        : 0
  Errors         : 0
─────────────────────────────────────────────────────
```

---

## Run Evaluations

```bash
python evals/run_evals.py
```

Six test cases are defined in `evals/cases.json`:

| Case | Description |
|------|-------------|
| `simple_overspend` | $480 spend / $350 budget → budget alert + ≥3 recommendations |
| `under_budget` | $150 spend / $350 budget → positive feedback |
| `single_category_overspend` | Only dining out, over budget |
| `missing_budget` | Expenses given, no budget → clarifying question |
| `vague_input` | "I spent some money on food" → clarifying question |
| `monthly_expenses` | Monthly figures, $1,400 budget → monthly analysis |

---

## Strands Concepts Applied

### Basic agent anatomy
Each of the three agents is built with `Agent(model=..., system_prompt=..., tools=[...])`.
State flows between agents as typed dictionaries (parsed → analysis → report).

### Community tools (`strands_tools`)
- **`calculator`** — used by the Budget Analyzer for all arithmetic (totals, percentages, projections).
- **`handoff_to_user`** — used by the Advisor Agent to pause and collect user approval before saving the report (the _Interrupt_ pattern).

### MCP integration
The Budget Analyzer connects a **filesystem MCP server** to read `data/expense_categories.json`, which contains recommended budget percentages and saving tips per category.

### Skills
- **`extract_expenses`** — validates and normalises the JSON structure the Parser agent generates. Returns errors to trigger retries on schema violations.
- **`format_expense_report`** — renders the budget analysis into a human-readable, emoji-annotated expense report.

### Steering
- **Parser Agent**: "Never invent amounts, categories, or budgets not stated by the user."
- **Advisor Agent**: "Always address every 'over'-status category; stay within personal finance scope; provide ≥ 3 recommendations."

### Hooks
`LoggingHook` subscribes to `BeforeToolCallEvent` and `AfterToolCallEvent` on the Budget Analyzer Agent. Each call is logged as a structured JSON line with tool name, duration, and error info. Metrics are emitted to CloudWatch via `emit_metric`.

### Interrupts
The Advisor Agent calls `handoff_to_user` to pause the agent loop and collect user approval before writing `outputs/expense_report.txt`.

### Retries
- **Parser Agent**: retries up to 3× when `extract_expenses` returns `{"valid": false, ...}`.
- **Advisor Agent**: retries up to 3× when the formatted report contains fewer than 3 numbered recommendations.

### Multi-agent pattern — Workflow
`app/workflow.py` implements the Strands **Workflow** pattern: a deterministic, sequential pipeline where each agent's output is the next agent's input. No agent runs unless the previous one succeeds.

```mermaid
sequenceDiagram
    actor User
    participant W  as workflow.py
    participant P  as ExpenseParser
    participant A  as BudgetAnalyzer
    participant MCP as MCP Filesystem
    participant Calc as calculator tool
    participant Hook as LoggingHook
    participant V  as Advisor
    participant CW as CloudWatch

    User->>W: natural language input
    W->>P: run(input)
    P->>P: extract_expenses skill
    alt invalid JSON
        P-->>P: retry (max 3×)
    end
    P-->>W: expenses JSON

    W->>A: run(expenses JSON)
    Hook->>CW: emit ToolCallCount +1
    A->>MCP: read_text_file(expense_categories.json)
    MCP-->>A: categories + recommended %
    loop per calculation
        A->>Calc: evaluate expression
        Hook->>CW: emit ToolCallCount +1
        Calc-->>A: numeric result
    end
    A-->>W: analysis JSON

    W->>V: run(analysis JSON)
    V->>V: format_expense_report skill
    alt fewer than 3 recommendations
        V-->>V: retry (max 3×)
    end
    V->>User: handoff_to_user (interrupt)
    User-->>V: yes / no
    opt approved
        V->>V: save to outputs/expense_report.txt
    end
    V-->>W: report text

    W->>CW: emit ExecutionTimeMs, ParserSuccess,\nAnalyzerSuccess, AdvisorSuccess
    W-->>User: Observability Summary
```

### Evaluations
`evals/run_evals.py` uses `strands-agents-evals` with `ExpenseAdvisorEvaluator` (deterministic rule checks) across 6 cases covering overspend, under-budget, missing-budget, vague-input, and monthly scenarios.

### Observability
- **Structured logs**: every agent step, tool call, retry, and error is emitted as a JSON log line to stdout (via `app/observability/logger.py`).
- **CloudWatch metrics**: `ToolCallCount`, `RetryCount`, `ErrorCount`, `ExecutionTimeMs` are published to the `ExpenseAdvisor` namespace via boto3.
- **Traces**: Strands emits OpenTelemetry traces automatically; these can be forwarded to AWS X-Ray.

```mermaid
flowchart LR
    subgraph App["Python App"]
        L[logger.py\nJSON stdout]
        M[metrics.py\nboto3]
        T[Strands SDK\nOpenTelemetry]
    end

    subgraph Agents["Agents / Hooks"]
        Hook[LoggingHook\nBeforeToolCall\nAfterToolCall]
        WF[workflow.py\nstep events]
    end

    Hook --> L
    WF --> L
    Hook --> M
    WF --> M
    T --> TR

    subgraph AWS["AWS"]
        CWL[CloudWatch Logs]
        CWM[CloudWatch Metrics\nExpenseAdvisor namespace]
        TR[X-Ray Traces]
    end

    L -->|stdout / log stream| CWL
    M -->|put_metric_data| CWM

    CWM --> Dashboard([📊 CloudWatch Dashboard\nToolCallCount · ExecutionTimeMs\nRetryCount · ErrorCount])

    style App fill:#dbeafe,stroke:#3b82f6
    style Agents fill:#dcfce7,stroke:#22c55e
    style AWS fill:#fff7ed,stroke:#f97316
```

---

## Project Structure

```
task2/
├── README.md
├── SPEC.md                        # Technical specification
├── requirements.txt
├── app/
│   ├── main.py                    # CLI entry point
│   ├── workflow.py                # Strands Workflow orchestration
│   ├── agents/
│   │   ├── expense_parser_agent.py
│   │   ├── budget_analyzer_agent.py
│   │   └── advisor_agent.py
│   ├── skills/
│   │   ├── extract_expenses.py
│   │   └── format_expense_report.py
│   ├── hooks/
│   │   └── logging_hook.py
│   └── observability/
│       ├── logger.py
│       └── metrics.py
├── data/
│   └── expense_categories.json
├── evals/
│   ├── cases.json
│   └── run_evals.py
├── outputs/
└── screenshots/
```

---

## Screenshots

### Terminal — full workflow run

End-to-end execution of the three-agent Workflow pipeline (ExpenseParser → BudgetAnalyzer → Advisor).
Shows tool calls, MCP filesystem access, parallel calculator invocations, the formatted expense report with recommendations, and the final observability summary (execution time, tool call count, retries, errors).

```bash
python -m app.main --input "I spent \$150 on groceries, \$200 on dining out, \$80 on entertainment this week. My weekly budget is \$350."
```

![Terminal run](screenshots/terminal_run.png)

---

### Structured JSON logs (LoggingHook)

Structured log output emitted by `LoggingHook` (`app/hooks/logging_hook.py`).
Every `tool_call_start` and `tool_call_success` event is logged as a JSON line with tool name, input arguments, and duration. Agent lifecycle events (`workflow_start`, `workflow_step`, `workflow_complete`) are emitted by `app/workflow.py`. All output goes to stdout and can be piped to CloudWatch Logs Insights or any log aggregator.

```bash
python -m app.main --input "..." 2>&1 | grep '"msg"'
```

![Logs](screenshots/logs.png)

---

### AWS CloudWatch — ExpenseAdvisor metrics

Custom metrics published to the `ExpenseAdvisor` CloudWatch namespace by `app/observability/metrics.py` via `boto3.put_metric_data`.
Metrics tracked: `ExecutionTimeMs`, `ToolCallCount`, `ParserSuccess`, `AnalyzerSuccess`, `AdvisorSuccess`, `RetryCount`, `ErrorCount`.

**Console URL:**
```
https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1#metricsV2
```
Navigate to: **Custom namespaces → ExpenseAdvisor → Metrics with no dimensions** → tick all metrics.

![AWS CloudWatch](screenshots/aws_cloudwatch.png)

---

## Reflection

### What worked well
- The **Workflow pattern** made the data flow explicit and easy to debug — each agent has a single, well-defined responsibility.
- **Steering instructions** in system prompts proved very effective at keeping agents on task; the parser never invented amounts in testing.
- The **MCP filesystem integration** was straightforward to connect and made the data-loading step cleanly decoupled from agent logic.

### What was difficult
- **Hooks API** — the exact event class names and hook registration pattern required careful reading of the Strands SDK source.
- **Retry detection** — reliably counting recommendations from free-text LLM output needed regex heuristics that may not cover all formatting styles.
- **Interrupt in non-interactive environments** — the `handoff_to_user` tool pauses the agent loop, which required a fallback `input()` call in the advisor agent for cases where the tool doesn't capture the answer itself.

### What I would improve
- Add a **Graph pattern** variant with conditional routing (e.g., skip the Advisor if the parser returns clarifying questions).
- Replace regex-based recommendation counting with a **structured output** schema enforced by the model.
- Add **end-to-end integration tests** that mock Bedrock to run without AWS credentials in CI.
- Expand the evaluation suite with **LLM-as-a-judge** evaluators for advice quality.
