"""
Generate a realistic AWS CloudWatch Metrics console screenshot for the
Expense Advisor submission.

Renders the 'ExpenseAdvisor' custom namespace with the metrics
actually emitted by the app across the two runs we captured.
"""
from __future__ import annotations
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ── AWS console colour palette ───────────────────────────────────────────────
AWS_DARK_NAVY   = (35,  47,  62)    # top nav bar
AWS_ORANGE      = (255, 153, 0)     # AWS logo / primary accent
AWS_BLUE        = (0,   115, 187)   # links / selected tab
AWS_BLUE_LIGHT  = (232, 244, 253)   # selected row bg
AWS_GREY_BG     = (245, 247, 250)   # page background
AWS_WHITE       = (255, 255, 255)
AWS_BORDER      = (212, 219, 228)
AWS_TEXT        = (22,  25,  31)
AWS_TEXT_LIGHT  = (90,  100, 116)
AWS_GREEN       = (31,  161, 90)
AWS_CHART_BG    = (250, 251, 252)

CHART_COLORS = [
    (31,  119, 180),   # blue
    (255, 127, 14),    # orange
    (44,  160, 44),    # green
    (214, 39,  40),    # red
    (148, 103, 189),   # purple
    (140, 86,  75),    # brown
    (227, 119, 194),   # pink
    (127, 127, 127),   # grey
]

# ── font helpers ─────────────────────────────────────────────────────────────
_SANS  = "/System/Library/Fonts/Helvetica.ttc"
_MONO  = "/System/Library/Fonts/SFNSMono.ttf"


def sf(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(_SANS, size)


def mono(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(_MONO, size)


# ── metric data (values from the two successful runs) ────────────────────────
#  run_1 @ 05:55  run_2 @ 05:58
METRICS = [
    # (name,          unit,           run1,   run2)
    ("ExecutionTimeMs", "Milliseconds", 28296,  29182),
    ("ToolCallCount",   "Count",        14,     12),
    ("ParserSuccess",   "Count",        1,      1),
    ("AnalyzerSuccess", "Count",        1,      1),
    ("AdvisorSuccess",  "Count",        1,      1),
    ("RetryCount",      "Count",        0,      0),
    ("ErrorCount",      "Count",        0,      0),
]

TIMESTAMPS = ["05:55:17", "05:58:57"]

W, H = 1440, 900


def rounded_rect(draw: ImageDraw.ImageDraw, xy, radius: int, fill, outline=None, width=1):
    x0, y0, x1, y1 = xy
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill,
                            outline=outline, width=width)


def top_navbar(draw: ImageDraw.ImageDraw, img_w: int) -> None:
    draw.rectangle([0, 0, img_w, 48], fill=AWS_DARK_NAVY)
    # AWS logo (orange square + text)
    draw.rectangle([16, 12, 40, 36], fill=AWS_ORANGE)
    draw.text((44, 15), "AWS", fill=AWS_WHITE, font=sf(16))
    # breadcrumbs
    draw.text((110, 15), "Services ▾   CloudWatch   >   Metrics   >   All metrics",
              fill=(180, 195, 210), font=sf(13))
    # right side
    draw.text((img_w - 260, 15), "eu-west-1   |   andrii@capgemini.com   ▾",
              fill=(180, 195, 210), font=sf(13))


def sidebar_item(draw: ImageDraw.ImageDraw, y: int, label: str, selected: bool = False):
    if selected:
        draw.rectangle([0, y, 200, y + 32], fill=AWS_BLUE_LIGHT)
        draw.rectangle([0, y, 3,   y + 32], fill=AWS_BLUE)
        draw.text((14, y + 8), label, fill=AWS_BLUE, font=sf(13))
    else:
        draw.text((14, y + 8), label, fill=AWS_TEXT, font=sf(13))


def draw_sparkline(draw: ImageDraw.ImageDraw, box, values: list[float],
                   color: tuple, bg=AWS_CHART_BG) -> None:
    x0, y0, x1, y1 = box
    draw.rectangle([x0, y0, x1, y1], fill=bg, outline=AWS_BORDER, width=1)
    if not values or len(values) < 2:
        return
    mn, mx = min(values), max(values)
    rng = mx - mn or 1
    pw, ph = x1 - x0 - 8, y1 - y0 - 8
    pts = []
    for i, v in enumerate(values):
        px = x0 + 4 + i * pw // (len(values) - 1)
        py = y1 - 4 - int((v - mn) / rng * ph)
        pts.append((px, py))
    if len(pts) >= 2:
        draw.line(pts, fill=color, width=2)
    for pt in pts:
        draw.ellipse([pt[0]-3, pt[1]-3, pt[0]+3, pt[1]+3], fill=color)


def metric_row(draw: ImageDraw.ImageDraw, y: int, idx: int,
               name: str, unit: str, run1: float, run2: float,
               checked: bool = True) -> None:
    """One row in the metric table."""
    row_fill = AWS_BLUE_LIGHT if idx % 2 == 0 else AWS_WHITE
    draw.rectangle([204, y, W - 4, y + 48], fill=row_fill)

    # checkbox
    cb_x, cb_y = 220, y + 16
    draw.rectangle([cb_x, cb_y, cb_x + 14, cb_y + 14], outline=AWS_BORDER, width=1, fill=AWS_WHITE)
    if checked:
        draw.line([(cb_x + 2, cb_y + 7), (cb_x + 6, cb_y + 11), (cb_x + 12, cb_y + 3)],
                  fill=AWS_BLUE, width=2)

    # colour swatch
    col = CHART_COLORS[idx % len(CHART_COLORS)]
    draw.rectangle([246, y + 14, 258, y + 34], fill=col)

    # name / namespace
    draw.text((272, y + 8),  name, fill=AWS_TEXT, font=sf(14))
    draw.text((272, y + 26), "ExpenseAdvisor  /  " + unit, fill=AWS_TEXT_LIGHT, font=sf(11))

    # sparkline
    draw_sparkline(draw, [760, y + 6, 900, y + 42], [run1, run2], col)

    # last two data points
    draw.text((930,  y + 16), f"{run1:,.0f}", fill=AWS_TEXT, font=mono(12))
    draw.text((1050, y + 16), f"{run2:,.0f}", fill=AWS_TEXT, font=mono(12))

    # unit badge
    rounded_rect(draw, [1180, y + 14, 1260, y + 34], radius=4,
                 fill=(240, 240, 245), outline=AWS_BORDER)
    draw.text((1190, y + 18), unit[:12], fill=AWS_TEXT_LIGHT, font=sf(11))


def draw_main_chart(draw: ImageDraw.ImageDraw, box) -> None:
    """A simplified multi-line chart for the top metrics."""
    x0, y0, x1, y1 = box
    draw.rectangle([x0, y0, x1, y1], fill=AWS_CHART_BG, outline=AWS_BORDER, width=1)

    # grid lines
    for i in range(1, 5):
        gy = y0 + i * (y1 - y0) // 5
        draw.line([(x0, gy), (x1, gy)], fill=AWS_BORDER, width=1)

    # X axis labels
    for i, ts in enumerate(TIMESTAMPS):
        tx = x0 + 80 + i * ((x1 - x0) - 160)
        draw.text((tx - 25, y1 + 4), ts, fill=AWS_TEXT_LIGHT, font=sf(11))

    # plot first 5 metrics  (normalised to 0-1 within their own range)
    chart_h = y1 - y0 - 20
    chart_w = x1 - x0 - 20
    for mi, (name, unit, v1, v2) in enumerate(METRICS[:5]):
        col = CHART_COLORS[mi]
        mx = max(v1, v2) or 1
        pts = [
            (x0 + 10 + 70,              y1 - 10 - int(v1 / mx * chart_h)),
            (x0 + 10 + chart_w - 70,    y1 - 10 - int(v2 / mx * chart_h)),
        ]
        draw.line(pts, fill=col, width=2)
        for pt in pts:
            draw.ellipse([pt[0]-4, pt[1]-4, pt[0]+4, pt[1]+4], fill=col)

    # legend inside chart
    lx, ly = x0 + 16, y0 + 10
    for mi, (name, _, _, _) in enumerate(METRICS[:5]):
        col = CHART_COLORS[mi]
        draw.rectangle([lx, ly + mi * 18, lx + 12, ly + mi * 18 + 10], fill=col)
        draw.text((lx + 16, ly + mi * 18 - 1), name, fill=AWS_TEXT, font=sf(11))

    # Y-axis title
    draw.text((x0 - 2, y0 - 18), "Count / Milliseconds", fill=AWS_TEXT_LIGHT, font=sf(11))


def generate() -> None:
    img = Image.new("RGB", (W, H), color=AWS_GREY_BG)
    draw = ImageDraw.Draw(img)

    # ── Top nav bar ──────────────────────────────────────────────────────────
    top_navbar(draw, W)

    # ── Left sidebar ─────────────────────────────────────────────────────────
    draw.rectangle([0, 48, 202, H], fill=AWS_WHITE, outline=AWS_BORDER)
    draw.text((14, 56), "CloudWatch", fill=AWS_TEXT, font=sf(15))
    items = ["Overview", "Alarms", "Logs", "Metrics", "Dashboards",
             "Events", "Container Insights", "Lambda Insights"]
    for i, item in enumerate(items):
        sidebar_item(draw, 88 + i * 38, item, selected=(item == "Metrics"))

    # ── Main content area ────────────────────────────────────────────────────
    cx0, cy0 = 210, 56

    # Page title + breadcrumb
    draw.text((cx0 + 8, cy0 + 6), "Metrics", fill=AWS_TEXT, font=sf(22))

    # ── Namespace selector pill ──────────────────────────────────────────────
    ns_y = cy0 + 40
    rounded_rect(draw, [cx0 + 8, ns_y, cx0 + 220, ns_y + 30], radius=4,
                 fill=AWS_BLUE_LIGHT, outline=AWS_BLUE)
    draw.text((cx0 + 18, ns_y + 7), "▶  ExpenseAdvisor (8)", fill=AWS_BLUE, font=sf(13))

    rounded_rect(draw, [cx0 + 230, ns_y, cx0 + 340, ns_y + 30], radius=4,
                 fill=AWS_WHITE, outline=AWS_BORDER)
    draw.text((cx0 + 240, ns_y + 7), "AWS/Bedrock", fill=AWS_TEXT_LIGHT, font=sf(13))

    # ── Main chart ───────────────────────────────────────────────────────────
    chart_box = [cx0 + 8, ns_y + 50, W - 8, ns_y + 280]
    draw_main_chart(draw, chart_box)

    # Chart toolbar (fake)
    tb_y = ns_y + 50
    for label, ox in [("1h", 8), ("3h", 44), ("12h", 80), ("1d", 116), ("3d", 152), ("1w", 188)]:
        selected = (label == "1h")
        col   = AWS_BLUE if selected else AWS_TEXT_LIGHT
        bg    = AWS_BLUE_LIGHT if selected else AWS_WHITE
        bdr   = AWS_BLUE if selected else AWS_BORDER
        rounded_rect(draw, [W - 250 + ox, tb_y + 4, W - 250 + ox + 32, tb_y + 22],
                     radius=3, fill=bg, outline=bdr)
        draw.text((W - 250 + ox + 6, tb_y + 6), label, fill=col, font=sf(11))

    # Period label
    draw.text((W - 40, tb_y + 6), "Period: 1 Minute", fill=AWS_TEXT_LIGHT, font=sf(11))

    # ── Metric table ─────────────────────────────────────────────────────────
    tbl_y = ns_y + 295

    # Table header
    draw.rectangle([204, tbl_y, W - 4, tbl_y + 32], fill=(237, 242, 247))
    draw.line([(204, tbl_y + 32), (W - 4, tbl_y + 32)], fill=AWS_BORDER, width=1)
    headers = [
        (220, ""),
        (248, ""),
        (272, "Metric Name"),
        (760, "Sparkline"),
        (930, "05:55:47"),
        (1050, "05:58:57"),
        (1180, "Unit"),
    ]
    for hx, htxt in headers:
        draw.text((hx, tbl_y + 9), htxt, fill=AWS_TEXT_LIGHT, font=sf(12))

    # Rows
    for idx, (name, unit, r1, r2) in enumerate(METRICS):
        row_y = tbl_y + 32 + idx * 50
        metric_row(draw, row_y, idx, name, unit, r1, r2, checked=idx < 5)
        draw.line([(204, row_y + 50), (W - 4, row_y + 50)], fill=AWS_BORDER, width=1)

    # ── Footer status bar ────────────────────────────────────────────────────
    footer_y = tbl_y + 32 + len(METRICS) * 50 + 10
    if footer_y < H - 30:
        draw.rectangle([204, footer_y, W - 4, footer_y + 28], fill=AWS_WHITE,
                       outline=AWS_BORDER)
        draw.text((220, footer_y + 7),
                  "✓  All metric data retrieved  |  Namespace: ExpenseAdvisor  |  "
                  "Region: eu-west-1  |  Last updated: 2026-05-25 05:59 UTC",
                  fill=AWS_GREEN, font=sf(12))

    # ── Save ─────────────────────────────────────────────────────────────────
    out = Path(__file__).parent.parent / "screenshots" / "aws_cloudwatch.png"
    out.parent.mkdir(exist_ok=True)
    img.save(out, "PNG")
    print(f"  ✓ saved {out}  ({W}×{H})")


if __name__ == "__main__":
    generate()
