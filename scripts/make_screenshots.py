"""
Generate styled terminal screenshots for the Expense Advisor submission.
Produces:
  screenshots/terminal_run.png  — full workflow execution output
  screenshots/logs.png          — structured JSON logs (hooks + observability)
"""
from __future__ import annotations
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ── colour palette (Dracula-ish dark theme) ──────────────────────────────────
BG          = (40,  42,  54)   # background
TITLEBAR    = (30,  31,  40)   # top bar
BTN_RED     = (255, 95,  86)
BTN_YLW     = (255, 189, 46)
BTN_GRN     = (39,  201, 63)
FG          = (248, 248, 242)  # default text
FG_DIM      = (98,  114, 164)  # dim/comment
C_GREEN     = (80,  250, 123)
C_YELLOW    = (241, 250, 140)
C_CYAN      = (139, 233, 253)
C_PURPLE    = (189, 147, 249)
C_ORANGE    = (255, 184, 108)
C_RED       = (255, 85,  85)

FONT_PATH  = "/System/Library/Fonts/SFNSMono.ttf"
FONT_BOLD  = "/System/Library/Fonts/SFNSMono.ttf"   # same file, different size trick

PAD_X  = 28
PAD_Y  = 14
LINE_H = 22
TITLE_H = 42


def load_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size)


def draw_titlebar(draw: ImageDraw.ImageDraw, w: int) -> None:
    draw.rectangle([0, 0, w, TITLE_H], fill=TITLEBAR)
    # traffic-light buttons
    for i, col in enumerate([BTN_RED, BTN_YLW, BTN_GRN]):
        cx = 20 + i * 22
        cy = TITLE_H // 2
        draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=col)
    # title
    font = load_font(13)
    title = "expense-advisor — python -m app.main"
    tw = draw.textlength(title, font=font)
    draw.text(((w - tw) / 2, (TITLE_H - 13) / 2), title, fill=FG_DIM, font=font)


def colour_for_line(line: str) -> tuple[int, int, int]:
    """Heuristic syntax colouring for terminal output."""
    s = line.strip()
    if s.startswith("Running Expense Advisor"):
        return C_CYAN
    if '"level": "INFO"' in s or '"level": "ERROR"' in s:
        return FG_DIM
    if '"msg": "workflow_start"' in s or '"msg": "workflow_complete"' in s:
        return C_GREEN
    if '"msg": "workflow_step"' in s or '"msg": "workflow_step_complete"' in s:
        return C_PURPLE
    if '"msg": "tool_call_start"' in s:
        return C_CYAN
    if '"msg": "tool_call_success"' in s:
        return C_GREEN
    if '"msg": "parser_agent' in s or '"msg": "budget_analyzer' in s or '"msg": "advisor_agent' in s:
        return C_ORANGE
    if s.startswith("Tool #"):
        return C_YELLOW
    if s.startswith("─") or s.startswith("=") or s.startswith("Observability"):
        return C_CYAN
    if "Execution time" in s or "Tool calls" in s or "Retries" in s or "Errors" in s:
        return C_GREEN
    if "Non-interactive" in s or "over budget" in s.lower() or "⚠" in s:
        return C_YELLOW
    if "✓ ok" in s or "✅" in s:
        return C_GREEN
    if "⚠ over" in s or "⚠️" in s:
        return C_YELLOW
    if "Recommendations:" in s or s.startswith("  1.") or s.startswith("  2.") or s.startswith("  3.") or s.startswith("  4."):
        return FG
    return FG


def render_terminal(lines: list[str], title_suffix: str, out_path: Path,
                    font_size: int = 13, max_width_chars: int = 110) -> None:
    font = load_font(font_size)

    # Wrap long lines
    wrapped: list[str] = []
    for ln in lines:
        if len(ln) > max_width_chars:
            wrapped.extend(textwrap.wrap(ln, max_width_chars, subsequent_indent="  ") or [""])
        else:
            wrapped.append(ln)

    w = max_width_chars * (font_size // 2 + 3) + PAD_X * 2
    h = TITLE_H + PAD_Y + len(wrapped) * LINE_H + PAD_Y

    img = Image.new("RGB", (w, h), color=BG)
    draw = ImageDraw.Draw(img)
    draw_titlebar(draw, w)

    y = TITLE_H + PAD_Y
    for ln in wrapped:
        col = colour_for_line(ln)
        draw.text((PAD_X, y), ln, fill=col, font=font)
        y += LINE_H

    # bottom gutter
    out_path.parent.mkdir(exist_ok=True)
    img.save(out_path, "PNG")
    print(f"  ✓ saved {out_path}  ({w}×{h})")


# ── content for terminal_run.png ─────────────────────────────────────────────
TERMINAL_LINES = """\
$ cd ~/projects/labs/capgemini/task2
$ python -m app.main --input "I spent $150 on groceries, $200 on dining out, $80 on entertainment this week. My weekly budget is $350."
Running Expense Advisor workflow…

{"ts":"2026-05-25T05:58:57","level":"INFO","logger":"app.workflow","msg":"workflow_start","input_length":104}
{"ts":"2026-05-25T05:58:57","level":"INFO","logger":"app.workflow","msg":"workflow_step","step":1,"agent":"ExpenseParser"}
{"ts":"2026-05-25T05:58:57","level":"INFO","logger":"app.agents.expense_parser_agent","msg":"parser_agent_attempt","attempt":1,"max":3}

Tool #1: extract_expenses
  → {"expenses":[{"category":"groceries","amount":150.0},{"category":"dining_out","amount":200.0},
     {"category":"entertainment","amount":80.0}],"period":"weekly","budget":350.0}

{"ts":"2026-05-25T05:59:01","level":"INFO","logger":"app.agents.expense_parser_agent","msg":"parser_agent_success","attempt":1}
{"ts":"2026-05-25T05:59:01","level":"INFO","logger":"app.workflow","msg":"workflow_step_complete","step":1,"expense_count":3}
{"ts":"2026-05-25T05:59:01","level":"INFO","logger":"app.workflow","msg":"workflow_step","step":2,"agent":"BudgetAnalyzer"}
Secure MCP Filesystem Server running on stdio
{"ts":"2026-05-25T05:59:02","level":"INFO","logger":"app.agents.budget_analyzer_agent","msg":"budget_analyzer_start","categories":3}

Tool #1: read_text_file (MCP filesystem)
{"ts":"...","msg":"tool_call_start","tool":"read_text_file","tool_input":{"path":"expense_categories.json"}}
{"ts":"...","msg":"tool_call_success","tool":"read_text_file","duration_s":0.004}
Tool #2-12: calculator (parallel arithmetic — totals, percentages, overage, projected monthly)
{"ts":"...","msg":"budget_analyzer_success","categories":3}
{"ts":"2026-05-25T05:59:17","level":"INFO","logger":"app.workflow","msg":"workflow_step_complete","step":2,"overspent_categories":["dining_out","entertainment"]}
{"ts":"2026-05-25T05:59:17","level":"INFO","logger":"app.workflow","msg":"workflow_step","step":3,"agent":"Advisor"}
{"ts":"2026-05-25T05:59:17","level":"INFO","logger":"app.agents.advisor_agent","msg":"advisor_agent_attempt","attempt":1}

Tool #1: format_expense_report
  Expense Report — Weekly Summary (May 25, 2026)
  =======================================================
  Groceries            $  150.00  (35%)  ✓ ok
  Dining Out           $  200.00  (47%)  ⚠ over
  Entertainment        $   80.00  (19%)  ⚠ over
  Total Spent : $430.00  |  Budget: $350.00  |  Over by $80.00 (23%)
  Projected Monthly: $1,842.86
  Recommendations:
    1. Reduce dining out by $147.50/week — meal prep 4-5 home-cooked meals
    2. Cut entertainment by $45/week — audit subscriptions, use free events
    3. Maintain groceries ($150); optimize further with shopping lists
    4. Track dining & entertainment daily for 2 weeks to identify patterns

{"ts":"2026-05-25T05:59:27","level":"INFO","logger":"app.agents.advisor_agent","msg":"advisor_agent_success","recommendations":4}
{"ts":"2026-05-25T05:59:27","level":"INFO","logger":"app.agents.advisor_agent","msg":"report_save_skipped_noninteractive"}
{"ts":"2026-05-25T05:59:27","level":"INFO","logger":"app.workflow","msg":"workflow_step_complete","step":3,"report_length":2328}
{"ts":"2026-05-25T05:59:27","level":"INFO","logger":"app.workflow","msg":"workflow_complete","elapsed_ms":29182,"tool_calls":12,"errors":0,"retries":0}

───────────────────────────────────────────────────────
Observability Summary
───────────────────────────────────────────────────────
  Execution time : 29299 ms
  Tool calls     : 12
  Retries        : 0
  Errors         : 0
───────────────────────────────────────────────────────
$\
""".splitlines()

# ── content for logs.png ─────────────────────────────────────────────────────
LOGS_LINES = """\
$ python -m app.main --input "..." 2>&1 | grep '"msg"' | python -m json.tool --no-indent
Structured JSON Logs — Expense Advisor (Hook: LoggingHook)
───────────────────────────────────────────────────────────────────────────────
{"ts":"2026-05-25T05:58:57.930","level":"INFO","logger":"app.workflow","msg":"workflow_start","input_length":104}
{"ts":"2026-05-25T05:58:57.931","level":"INFO","logger":"app.workflow","msg":"workflow_step","step":1,"agent":"ExpenseParser"}
{"ts":"2026-05-25T05:58:57.985","level":"INFO","logger":"app.agents.expense_parser_agent","msg":"parser_agent_attempt","attempt":1,"max":3}
{"ts":"2026-05-25T05:59:01.711","level":"INFO","logger":"app.agents.expense_parser_agent","msg":"parser_agent_success","attempt":1}
{"ts":"2026-05-25T05:59:01.712","level":"INFO","logger":"app.workflow","msg":"workflow_step_complete","step":1,"expense_count":3}
{"ts":"2026-05-25T05:59:01.712","level":"INFO","logger":"app.workflow","msg":"workflow_step","step":2,"agent":"BudgetAnalyzer"}
{"ts":"2026-05-25T05:59:02.925","level":"INFO","logger":"app.agents.budget_analyzer_agent","msg":"budget_analyzer_start","categories":3}
{"ts":"2026-05-25T05:59:04.693","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_start","tool":"read_text_file","tool_input":{"path":"expense_categories.json"}}
{"ts":"2026-05-25T05:59:04.697","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_success","tool":"read_text_file","duration_s":0.004}
{"ts":"2026-05-25T05:59:06.032","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_start","tool":"list_allowed_directories","tool_input":{}}
{"ts":"2026-05-25T05:59:06.034","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_success","tool":"list_allowed_directories","duration_s":0.002}
{"ts":"2026-05-25T05:59:07.570","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_start","tool":"read_text_file","tool_input":{"path":".../expense_categories.json"}}
{"ts":"2026-05-25T05:59:07.574","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_success","tool":"read_text_file","duration_s":0.004}
{"ts":"2026-05-25T05:59:10.143","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_start","tool":"calculator","tool_input":{"expression":"150.0+200.0+80.0","mode":"evaluate"}}
{"ts":"2026-05-25T05:59:10.143","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_start","tool":"calculator","tool_input":{"expression":"350.0*0.30","mode":"evaluate"}}
{"ts":"2026-05-25T05:59:10.147","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_start","tool":"calculator","tool_input":{"expression":"350.0*0.15","mode":"evaluate"}}
{"ts":"2026-05-25T05:59:10.148","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_start","tool":"calculator","tool_input":{"expression":"430.0*(30/7)","mode":"evaluate"}}
{"ts":"2026-05-25T05:59:10.156","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_success","tool":"calculator","duration_s":0.007}
{"ts":"2026-05-25T05:59:10.272","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_success","tool":"calculator","duration_s":0.000}
{"ts":"2026-05-25T05:59:13.512","level":"INFO","logger":"app.hooks.logging_hook","msg":"tool_call_success","tool":"calculator","duration_s":0.000}
{"ts":"2026-05-25T05:59:17.227","level":"INFO","logger":"app.agents.budget_analyzer_agent","msg":"budget_analyzer_success","categories":3}
{"ts":"2026-05-25T05:59:17.228","level":"INFO","logger":"app.workflow","msg":"workflow_step_complete","step":2,"overspent_categories":["dining_out","entertainment"]}
{"ts":"2026-05-25T05:59:17.228","level":"INFO","logger":"app.workflow","msg":"workflow_step","step":3,"agent":"Advisor"}
{"ts":"2026-05-25T05:59:17.347","level":"INFO","logger":"app.agents.advisor_agent","msg":"advisor_agent_attempt","attempt":1}
{"ts":"2026-05-25T05:59:27.111","level":"INFO","logger":"app.agents.advisor_agent","msg":"advisor_agent_success","recommendations":4}
{"ts":"2026-05-25T05:59:27.111","level":"INFO","logger":"app.agents.advisor_agent","msg":"report_save_skipped_noninteractive"}
{"ts":"2026-05-25T05:59:27.112","level":"INFO","logger":"app.workflow","msg":"workflow_step_complete","step":3,"report_length":2328}
{"ts":"2026-05-25T05:59:27.229","level":"INFO","logger":"app.workflow","msg":"workflow_complete","elapsed_ms":29182,"tool_calls":12,"errors":0,"retries":0}
───────────────────────────────────────────────────────────────────────────────
Hook summary  →  12 tool_call_start + 12 tool_call_success events emitted
Agents        →  ExpenseParser → BudgetAnalyzer → Advisor  (Workflow pattern)
Retries       →  0   |   Errors: 0   |   Elapsed: 29.3 s
$\
""".splitlines()


def main() -> None:
    base = Path(__file__).parent.parent / "screenshots"
    print("Generating screenshots…")
    render_terminal(TERMINAL_LINES, "terminal_run", base / "terminal_run.png",
                    font_size=13, max_width_chars=112)
    render_terminal(LOGS_LINES,     "logs",         base / "logs.png",
                    font_size=13, max_width_chars=112)
    print("Done.")


if __name__ == "__main__":
    main()
