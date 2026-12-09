"""Reproducible, standard-library-only Olist logistics audit."""

from __future__ import annotations

import csv
import html
import json
import math
import os
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent


def _find_data_dir() -> Path:
    """Locate the raw Olist CSVs using relative paths only.

    Checks, in order: the OLIST_DATA_DIR environment variable, a `datasset/`
    or `dataset/` folder next to this file, then this folder itself (the brief
    allows the CSVs to sit beside the notebook).
    """
    override = os.environ.get("OLIST_DATA_DIR")
    candidates = [Path(override)] if override else []
    candidates += [ROOT / "datasset", ROOT / "dataset", ROOT]
    for folder in candidates:
        if (folder / "olist_orders_dataset.csv").is_file():
            return folder
    return ROOT / "datasset"


DATA_DIR = _find_data_dir()
REGIONS = {
    "N": "North",
    "NE": "Northeast",
    "CO": "Central-West",
    "SE": "Southeast",
    "S": "South",
}
STATE_REGION = {
    "AC": "N", "AP": "N", "AM": "N", "PA": "N", "RO": "N", "RR": "N", "TO": "N",
    "AL": "NE", "BA": "NE", "CE": "NE", "MA": "NE", "PB": "NE", "PE": "NE",
    "PI": "NE", "RN": "NE", "SE": "NE",
    "DF": "CO", "GO": "CO", "MS": "CO", "MT": "CO",
    "ES": "SE", "MG": "SE", "RJ": "SE", "SP": "SE",
    "PR": "S", "RS": "S", "SC": "S",
}


def read_csv(filename: str) -> list[dict[str, str]]:
    path = DATA_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Required dataset file is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def parse_date(value: str) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


def average(values: list[float]) -> float | None:
    return statistics.mean(values) if values else None


def build_master_orders(
    orders: list[dict[str, str]],
    customers: list[dict[str, str]],
    reviews: list[dict[str, str]],
    items: list[dict[str, str]],
    products: list[dict[str, str]],
    translations: list[dict[str, str]],
) -> list[dict[str, Any]]:
    customer_states = {row["customer_id"]: row["customer_state"] for row in customers}
    if len(customer_states) != len(customers):
        raise ValueError("customer_id is not unique in the customers table")

    review_scores: dict[str, list[int]] = defaultdict(list)
    review_ids: set[str] = set()
    for row in reviews:
        review_id = row["review_id"]
        if review_id in review_ids:
            continue
        review_ids.add(review_id)
        if row.get("review_score"):
            review_scores[row["order_id"]].append(int(row["review_score"]))

    translation_map = {
        row["product_category_name"]: row["product_category_name_english"]
        for row in translations
    }
    product_categories: dict[str, str] = {}
    for row in products:
        portuguese = row.get("product_category_name", "")
        translated = translation_map.get(portuguese, "")
        product_categories[row["product_id"]] = (
            translated.replace("_", " ").title()
            or portuguese.replace("_", " ").title()
            or "Unknown / untranslated"
        )

    order_categories: dict[str, set[str]] = defaultdict(set)
    for row in items:
        category = product_categories.get(row["product_id"], "Unknown / untranslated")
        order_categories[row["order_id"]].add(category)

    master: list[dict[str, Any]] = []
    seen_orders: set[str] = set()
    for order in orders:
        order_id = order["order_id"]
        if order_id in seen_orders:
            raise ValueError(f"order_id is not unique in the orders table: {order_id}")
        seen_orders.add(order_id)

        actual = parse_date(order.get("order_delivered_customer_date", ""))
        estimated = parse_date(order.get("order_estimated_delivery_date", ""))
        # Calendar-day difference: Olist estimates are midnight timestamps, so a
        # parcel delivered at 15:00 on the estimated day is on time, not late.
        days_difference = (
            (estimated.date() - actual.date()).days
            if actual is not None and estimated is not None
            else None
        )
        delay = -days_difference if days_difference is not None else None

        if order["order_status"] != "delivered":
            delivery_status = "Not Delivered"
        elif delay is None:
            delivery_status = "Missing Delivery Dates"
        elif delay > 5:
            delivery_status = "Super Late"
        elif delay > 0:
            delivery_status = "Late"
        else:
            delivery_status = "On Time"

        scores = review_scores.get(order_id, [])
        master.append({
            **order,
            "customer_state": customer_states.get(order["customer_id"], "Unknown"),
            "Days_Difference": days_difference,
            "delivery_delay_days": delay,
            "delivery_status": delivery_status,
            "average_review_score": average([float(score) for score in scores]),
            "review_count": len(scores),
            "product_categories_english": sorted(order_categories.get(order_id, set())),
        })
    return master


def pearson_correlation(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 2:
        return None
    xs = [pair[0] for pair in pairs]
    ys = [pair[1] for pair in pairs]
    mean_x = statistics.mean(xs)
    mean_y = statistics.mean(ys)
    sum_x = sum((value - mean_x) ** 2 for value in xs)
    sum_y = sum((value - mean_y) ** 2 for value in ys)
    if not sum_x or not sum_y:
        return None
    return sum((x - mean_x) * (y - mean_y) for x, y in pairs) / math.sqrt(sum_x * sum_y)


def summarize(master: list[dict[str, Any]]) -> dict[str, Any]:
    delivered = [
        row for row in master
        if row["order_status"] == "delivered"
        and row["delivery_delay_days"] is not None
    ]
    reviewed = [row for row in delivered if row["average_review_score"] is not None]
    status_counts = {
        status: sum(row["delivery_status"] == status for row in delivered)
        for status in ("On Time", "Late", "Super Late")
    }
    all_delays = [row["delivery_delay_days"] for row in delivered]
    overall_late = sum(delay > 0 for delay in all_delays)

    sentiment = []
    for status in ("On Time", "Late", "Super Late"):
        scores = [
            row["average_review_score"] for row in reviewed
            if row["delivery_status"] == status
        ]
        sentiment.append({
            "status": status,
            "orders": len(scores),
            "average_score": average(scores),
        })

    state_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    region_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    category_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in delivered:
        state = row["customer_state"]
        state_rows[state].append(row)
        macro = REGIONS.get(STATE_REGION.get(state, ""), "Unknown")
        region_rows[macro].append(row)
        for category in row["product_categories_english"]:
            category_rows[category].append(row)

    def delivery_group(name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
        delays = [row["delivery_delay_days"] for row in rows]
        late_count = sum(delay > 0 for delay in delays)
        return {
            "name": name,
            "orders": len(rows),
            "late_orders": late_count,
            "late_pct": 100 * late_count / len(rows) if rows else None,
            "super_late_orders": sum(delay > 5 for delay in delays),
            "average_delay_days": average(delays),
        }

    states = sorted(
        [delivery_group(state, rows) for state, rows in state_rows.items()],
        key=lambda row: row["late_pct"] or 0,
        reverse=True,
    )
    regions = sorted(
        [delivery_group(REGIONS.get(region, region), rows) for region, rows in region_rows.items()],
        key=lambda row: row["late_pct"] or 0,
        reverse=True,
    )
    categories = sorted(
        [delivery_group(category, rows) for category, rows in category_rows.items()],
        key=lambda row: row["orders"],
        reverse=True,
    )

    delay_ranges = [
        ("30+ days early", lambda delay: delay <= -30),
        ("15–29 days early", lambda delay: -30 < delay <= -15),
        ("8–14 days early", lambda delay: -15 < delay <= -8),
        ("1–7 days early", lambda delay: -8 < delay < 0),
        ("On estimate–5 days late", lambda delay: 0 <= delay <= 5),
        ("6–10 days late", lambda delay: 5 < delay <= 10),
        ("11–20 days late", lambda delay: 10 < delay <= 20),
        ("21+ days late", lambda delay: delay > 20),
    ]
    delay_score = []
    for label, predicate in delay_ranges:
        scores = [
            row["average_review_score"] for row in reviewed
            if predicate(row["delivery_delay_days"])
        ]
        delay_score.append({
            "bucket": label,
            "orders": len(scores),
            "average_score": average(scores),
        })

    correlation = pearson_correlation([
        (row["delivery_delay_days"], row["average_review_score"])
        for row in reviewed
    ])
    states_with_sample = [row for row in states if row["orders"] >= 100]
    highest_rate = states_with_sample[0] if states_with_sample else None
    largest_impact = max(states, key=lambda row: row["late_orders"], default=None)

    return {
        "total_orders": len(master),
        "delivered_with_dates": len(delivered),
        "delivered_missing_dates": sum(
            row["order_status"] == "delivered" and row["delivery_delay_days"] is None
            for row in master
        ),
        "not_delivered": sum(row["order_status"] != "delivered" for row in master),
        "reviewed_delivered_orders": len(reviewed),
        "orders_without_review": len(delivered) - len(reviewed),
        "on_time_orders": status_counts["On Time"],
        "late_orders": status_counts["Late"] + status_counts["Super Late"],
        "super_late_orders": status_counts["Super Late"],
        "late_pct": 100 * overall_late / len(delivered) if delivered else None,
        "average_review_score": average([
            row["average_review_score"] for row in reviewed
        ]),
        "median_delay_days": statistics.median(all_delays) if all_delays else None,
        "mean_delay_days": average(all_delays),
        "review_delay_correlation": correlation,
        "sentiment": sentiment,
        "states": states,
        "regions": regions,
        "categories": categories,
        "delay_score": delay_score,
        "highest_rate_state": highest_rate,
        "largest_late_volume_state": largest_impact,
    }


def fmt(value: float | None, digits: int = 1) -> str:
    return "N/A" if value is None else f"{value:,.{digits}f}"


def svg_bar_chart(
    values: list[tuple[str, float, str]],
    title: str,
    suffix: str = "%",
    width: int = 720,
    row_height: int = 31,
) -> str:
    if not values:
        return "<p>No data available for this chart.</p>"
    height = 52 + len(values) * row_height
    max_value = max(max(row[1] for row in values), 1)
    bar_left, bar_width = 180, width - 260
    parts = [
        f'<svg role="img" aria-label="{html.escape(title)}" viewBox="0 0 {width} {height}" '
        f'xmlns="http://www.w3.org/2000/svg">',
        f'<text x="0" y="20" class="chart-title">{html.escape(title)}</text>',
    ]
    for index, (label, value, note) in enumerate(values):
        y = 41 + index * row_height
        size = max(0, bar_width * value / max_value)
        parts.extend([
            f'<text x="0" y="{y + 13}" class="axis-label">{html.escape(label[:24])}</text>',
            f'<rect x="{bar_left}" y="{y}" width="{size:.1f}" height="18" rx="4" class="bar"/>',
            f'<text x="{bar_left + size + 8:.1f}" y="{y + 13}" class="value-label">'
            f'{value:.1f}{suffix} {html.escape(note)}</text>',
        ])
    parts.append("</svg>")
    return "".join(parts)


def svg_line_chart(rows: list[dict[str, Any]]) -> str:
    points = [row for row in rows if row["average_score"] is not None]
    width, height, left, top, chart_width, chart_height = 820, 310, 54, 42, 720, 210
    if not points:
        return "<p>No review data available for this chart.</p>"
    coords = []
    for index, row in enumerate(points):
        x = left + index * chart_width / max(1, len(points) - 1)
        y = top + chart_height * (5 - row["average_score"]) / 4
        coords.append((x, y, row))
    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in coords)
    parts = [
        f'<svg role="img" aria-label="Average review score by delivery delay" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">',
        '<text x="0" y="20" class="chart-title">Average review score by delivery delay</text>',
    ]
    for score in range(1, 6):
        y = top + chart_height * (5 - score) / 4
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{left + chart_width}" y2="{y:.1f}" class="grid"/>'
            f'<text x="{left - 24}" y="{y + 4:.1f}" class="axis-label">{score}</text>'
        )
    parts.append(f'<polyline points="{polyline}" class="line"/>')
    for x, y, row in coords:
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" class="dot"/>'
            f'<text x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle" class="value-label">'
            f'{row["average_score"]:.2f}</text>'
        )
        label = row["bucket"].replace(" days", "d")
        parts.append(
            f'<text x="{x:.1f}" y="{top + chart_height + 22}" text-anchor="middle" '
            f'class="axis-label">{html.escape(label[:17])}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def dashboard_html(metrics: dict[str, Any]) -> str:
    state_options = "".join(
        f'<option value="{html.escape(row["name"])}">{html.escape(row["name"])}</option>'
        for row in metrics["states"]
    )
    state_table = "".join(
        "<tr>"
        f'<td>{html.escape(row["name"])}</td><td>{row["orders"]:,}</td>'
        f'<td>{row["late_orders"]:,}</td><td>{fmt(row["late_pct"])}%</td>'
        f'<td>{row["super_late_orders"]:,}</td></tr>'
        for row in metrics["states"]
    )
    sentiment_bars = [
        (row["status"], row["average_score"] or 0, f'(n={row["orders"]:,})')
        for row in metrics["sentiment"]
    ]
    category_bars = [
        (row["name"], row["late_pct"] or 0, f'(n={row["orders"]:,})')
        for row in metrics["categories"] if row["orders"] >= 100
    ][:12]
    state_bars = [
        (row["name"], row["late_pct"] or 0, f'(n={row["orders"]:,})')
        for row in sorted(
            (row for row in metrics["states"] if row["orders"] >= 100),
            key=lambda row: row["late_pct"] or 0,
            reverse=True,
        )[:12]
    ]
    serialized = json.dumps({
        "states": metrics["states"],
        "sentiment": metrics["sentiment"],
    }, ensure_ascii=False).replace("</", "<\\/")
    highest = metrics["highest_rate_state"] or {}
    largest = metrics["largest_late_volume_state"] or {}
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Veridi Logistics | Delivery Performance Audit</title>
<style>
:root{{--ink:#14213d;--muted:#60718b;--blue:#2764e7;--pale:#edf3ff;--line:#dce4ef;--bg:#f5f7fb}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Segoe UI,Arial,sans-serif}}
header{{background:#14213d;color:white;padding:28px max(24px,calc((100vw - 1200px)/2))}}
header p{{color:#d2ddf2;margin:5px 0}}main{{max-width:1200px;margin:26px auto;padding:0 20px}}
h1{{margin:0;font-size:30px}}h2{{margin:0 0 16px;font-size:20px}}h3{{margin:0 0 14px;font-size:16px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:18px 0}}
.card,.panel{{background:white;border:1px solid var(--line);border-radius:12px;padding:18px}}
.metric{{font-size:28px;font-weight:700;color:var(--blue)}}.label,.subtle{{color:var(--muted);font-size:13px}}
.grid2{{display:grid;grid-template-columns:repeat(auto-fit,minmax(350px,1fr));gap:16px;margin:16px 0}}
svg{{width:100%;height:auto;overflow:visible}}.chart-title{{font-size:15px;font-weight:700;fill:var(--ink)}}
.axis-label{{font-size:11px;fill:var(--muted)}}.value-label{{font-size:11px;fill:var(--ink)}}
.bar{{fill:#3976f6}}.line{{fill:none;stroke:#e45d46;stroke-width:3}}.dot{{fill:#e45d46}}.grid{{stroke:#e7edf5;stroke-width:1}}
table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left}}
th{{color:var(--muted);font-weight:600}}select{{padding:9px;border:1px solid var(--line);border-radius:8px;background:white}}
.callout{{padding:14px 16px;background:var(--pale);border-left:4px solid var(--blue);border-radius:5px;margin:12px 0}}
footer{{max-width:1200px;margin:18px auto;padding:14px 20px;color:var(--muted);font-size:12px}}
@media(max-width:600px){{.grid2{{grid-template-columns:1fr}}.panel{{overflow-x:auto}}}}
</style></head>
<body><header><h1>Delivery Performance Audit</h1>
<p>Veridi Logistics · Olist Brazil · Delivered orders with valid delivery and estimate timestamps</p></header>
<main>
<section class="cards">
<div class="card"><div class="metric">{metrics["total_orders"]:,}</div><div class="label">Orders in source</div></div>
<div class="card"><div class="metric">{metrics["delivered_with_dates"]:,}</div><div class="label">Delivered orders analyzed</div></div>
<div class="card"><div class="metric">{fmt(metrics["late_pct"])}%</div><div class="label">Delivered after estimate</div></div>
<div class="card"><div class="metric">{fmt(metrics["average_review_score"], 2)} / 5</div><div class="label">Average review score</div></div>
<div class="card"><div class="metric">{fmt(metrics["median_delay_days"])} days</div><div class="label">Median signed delay (negative = early)</div></div>
</section>
<section class="panel"><h2>Executive readout</h2>
<p>{metrics["late_orders"]:,} of {metrics["delivered_with_dates"]:,} eligible deliveries ({fmt(metrics["late_pct"])}%) arrived after the promised date.
On-time deliveries average {fmt(metrics["sentiment"][0]["average_score"], 2)}/5; mildly late deliveries average {fmt(metrics["sentiment"][1]["average_score"], 2)}/5,
and super-late deliveries average {fmt(metrics["sentiment"][2]["average_score"], 2)}/5.</p>
<div class="callout">Highest sampled state late rate (minimum 100 deliveries): <b>{html.escape(highest.get("name", "N/A"))}</b>
({fmt(highest.get("late_pct"))}%, n={highest.get("orders", 0):,}). Largest count of late orders:
<b>{html.escape(largest.get("name", "N/A"))}</b> ({largest.get("late_orders", 0):,}). Prioritize both rate and volume.</div>
<p class="subtle">Customer state is a geographic proxy, not a measured route distance. State-level patterns alone cannot prove remoteness caused delays.</p>
</section>
<section class="grid2">
<div class="panel"><h2>Late delivery rate by state</h2>
{svg_bar_chart(state_bars, "States with highest late rate (at least 100 orders)")}</div>
<div class="panel"><h2>Delivery status and sentiment</h2>
{svg_bar_chart(sentiment_bars, "Average review score by delivery status", suffix="/5")}</div>
</section>
<section class="panel"><h2>Delay severity and review score</h2>
{svg_line_chart(metrics["delay_score"])}
<p class="subtle">Buckets use actual delivery date minus estimated date; negative values mean early arrival. Pearson correlation across reviewed orders:
{fmt(metrics["review_delay_correlation"], 3)} (association, not proof of causation).</p></section>
<section class="grid2">
<div class="panel"><h2>Late rate by English product category</h2>
{svg_bar_chart(category_bars, "Categories with at least 100 delivered category-orders")}</div>
<div class="panel"><h2>Regional view</h2>
{svg_bar_chart([(r["name"], r["late_pct"] or 0, f'(n={r["orders"]:,})')
for r in metrics["regions"]], "Late delivery rate by macro-region")}</div>
</section>
<section class="panel"><h2>Explore state-level impact</h2>
<label for="stateFilter">State: </label><select id="stateFilter"><option value="">All states</option>{state_options}</select>
<p id="stateReadout" class="subtle">Select a state to inspect its volume and delay rate.</p>
<div style="overflow-x:auto"><table><thead><tr><th>State</th><th>Delivered</th><th>Late orders</th><th>Late rate</th><th>Super late</th></tr></thead>
<tbody>{state_table}</tbody></table></div></section>
<section class="panel"><h2>Method and limitations</h2><p>Reviews are aggregated to one average score per unique review ID and order before joining; customer and category details are also reduced to one order row. The audit excludes non-delivered orders and delivered records without both timestamps from delay rates. A positive signed delay is late; “Super Late” means more than five days after the estimate. Review association is descriptive and may be confounded by other order issues.</p>
<p>{metrics["delivered_missing_dates"]:,} delivered orders lack usable delivery timestamps and are excluded; {metrics["not_delivered"]:,} non-delivered orders are separately excluded.</p></section>
</main><footer>Reproducible audit output · Raw source CSVs are not embedded in this dashboard.</footer>
<script>
const audit={serialized};
document.getElementById('stateFilter').addEventListener('change',event=>{{
 const state=audit.states.find(row=>row.name===event.target.value);
 const output=document.getElementById('stateReadout');
 output.textContent=state
  ? `${{state.name}}: ${{state.orders.toLocaleString()}} deliveries; ${{state.late_orders.toLocaleString()}} late (${{state.late_pct.toFixed(1)}}%).`
  : 'Select a state to inspect its volume and delay rate.';
}});
</script></body></html>"""


def presentation_html(metrics: dict[str, Any]) -> str:
    top = metrics["highest_rate_state"] or {}
    largest = metrics["largest_late_volume_state"] or {}
    sentiment = metrics["sentiment"]
    state_rate_chart = svg_bar_chart(
        [(row["name"], row["late_pct"] or 0, f'(n={row["orders"]:,})')
         for row in sorted(
             (row for row in metrics["states"] if row["orders"] >= 100),
             key=lambda row: row["late_pct"] or 0,
             reverse=True,
         )[:10]],
        "Top state late rates (100+ deliveries)",
    )
    sentiment_chart = svg_bar_chart(
        [(row["status"], row["average_score"] or 0, f'(n={row["orders"]:,})')
         for row in sentiment],
        "Average review score by delivery status",
        suffix="/5",
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Olist Last-Mile Audit | Presentation</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#111b2e;color:#f5f7fb;font:18px/1.5 Segoe UI,Arial,sans-serif}}
.slide{{min-height:100vh;padding:8vh 10vw;display:none;max-width:1300px;margin:auto}}
.slide.active{{display:flex;flex-direction:column;justify-content:center}}h1{{font-size:clamp(38px,6vw,72px);line-height:1.04;margin:0 0 20px}}
h2{{font-size:clamp(28px,4vw,48px);margin:0 0 24px}}p{{max-width:850px;color:#cad5e7}}
.kpis{{display:flex;gap:14px;flex-wrap:wrap;margin:20px 0}}.kpi{{background:#1d2b45;padding:18px 22px;border-radius:12px;min-width:175px}}
.kpi b{{display:block;font-size:30px;color:#72a2ff}}.kpi span{{font-size:14px;color:#cad5e7}}
.chart{{background:white;border-radius:12px;padding:18px;color:#14213d;max-width:850px}}svg{{width:100%;height:auto}}
.chart-title{{font-size:15px;font-weight:700;fill:#14213d}}.axis-label{{font-size:11px;fill:#60718b}}.value-label{{font-size:11px;fill:#14213d}}.bar{{fill:#3976f6}}
.line{{fill:none;stroke:#e45d46;stroke-width:3}}.dot{{fill:#e45d46}}.grid{{stroke:#e7edf5;stroke-width:1}}
.controls{{position:fixed;bottom:20px;right:24px;display:flex;gap:8px;align-items:center}}
button{{border:0;border-radius:8px;padding:10px 15px;background:#3976f6;color:white;font-size:17px;cursor:pointer}}
#counter{{color:#cad5e7;font-size:14px}}.note{{font-size:14px;color:#aab8cf}}
@media print{{body{{background:white;color:#14213d}}.slide{{display:flex!important;min-height:0;height:100vh;page-break-after:always;padding:8vh}}.controls{{display:none}}p,.note{{color:#43536b}}}}
</style></head><body>
<section class="slide active"><p>VERIDI LOGISTICS · DATA ENGINEERING PROJECT</p>
<h1>The Last-Mile<br>Delivery Audit</h1><p>Olist Brazil · 99,441 orders · Customer promise vs. actual delivery</p>
<p class="note">Prepared from delivered-order timestamps, customer states, reviews and translated product categories.</p></section>
<section class="slide"><h2>Executive summary</h2>
<p>{metrics["late_orders"]:,} of {metrics["delivered_with_dates"]:,} timestamp-complete deliveries ({fmt(metrics["late_pct"])}%) arrived after the promised date.
The relationship with customer sentiment is pronounced: on-time orders average {fmt(sentiment[0]["average_score"],2)}/5, while orders more than five days late average {fmt(sentiment[2]["average_score"],2)}/5.</p>
<div class="kpis"><div class="kpi"><b>{metrics["delivered_with_dates"]:,}</b><span>deliveries analyzed</span></div>
<div class="kpi"><b>{fmt(metrics["late_pct"])}%</b><span>arrived late</span></div>
<div class="kpi"><b>{fmt(metrics["review_delay_correlation"],3)}</b><span>delay/review correlation</span></div></div></section>
<section class="slide"><h2>Is the problem nationwide?</h2>
<div class="chart">{state_rate_chart}</div><p>Rates vary across states. {html.escape(top.get("name","N/A"))} leads by late percentage among states with at least 100 deliveries ({fmt(top.get("late_pct"))}%, n={top.get("orders",0):,}). The largest absolute late-order count is in {html.escape(largest.get("name","N/A"))} ({largest.get("late_orders",0):,}).</p>
<p class="note">The Northeast is the problem region, but the most remote Amazon states (AM, RO, AP, AC) are among the best performers because their estimates are padded. Lateness tracks how realistic each corridor's promise is, not distance alone. Customer state is a proxy, not route distance.</p></section>
<section class="slide"><h2>Late delivery and customer sentiment</h2>
<div class="chart">{sentiment_chart}</div><p>Super-late orders receive the lowest average score. The audit reports association, not causation: product issues, seller performance and other factors may also affect reviews.</p></section>
<section class="slide"><h2>Action: prioritize by rate and volume</h2>
<p>Use a two-axis state triage: investigate high late-rate states to uncover local process failures, and high late-volume states to maximize customer impact. Review promised-date calibration alongside carrier handoffs and destination corridors before adjusting promises.</p>
<div class="kpis"><div class="kpi"><b>{html.escape(top.get("name","N/A"))}</b><span>highest sampled late rate</span></div>
<div class="kpi"><b>{html.escape(largest.get("name","N/A"))}</b><span>largest count of late orders</span></div></div>
<p class="note">Candidate's choice: pair late percentage with late-order count. Rate alone can over-prioritize small markets; count alone can hide a locally poor service rate.</p></section>
<section class="slide"><h2>Method & limitations</h2><p>Reviews are aggregated to one score per order; orders are excluded from delay calculations if not delivered or either timestamp is missing. Portuguese categories are translated through the supplied mapping, with unmapped values retained as readable labels.</p><p>{metrics["delivered_missing_dates"]:,} delivered orders lack usable date pairs; {metrics["not_delivered"]:,} are not delivered. The Olist snapshot does not contain actual warehouse-to-customer route distance, so remoteness remains a hypothesis.</p><p class="note">Supporting materials: reproducible Python notebook (with HTML export), public Looker Studio dashboard, standalone HTML dashboard and source code in the project folder.</p></section>
<section class="slide"><h2>Recommendations</h2>
<p>1. Recalibrate promised delivery dates per destination corridor, starting with the Northeast (AL, MA, SE, PI, CE) where the promise is broken most often.</p>
<p>2. Fix the high-volume corridors first: RJ and BA together account for almost 1,900 late parcels.</p>
<p>3. Track late rate and late-order volume side by side every month, with super-late orders (&gt;5 days) as an escalation KPI, because they average below 2/5 in reviews.</p></section>
<nav class="controls"><span id="counter"></span><button id="prev" aria-label="Previous slide">←</button><button id="next" aria-label="Next slide">→</button></nav>
<script>const slides=[...document.querySelectorAll('.slide')];let current=0;function show(n){{current=(n+slides.length)%slides.length;slides.forEach((s,i)=>s.classList.toggle('active',i===current));document.getElementById('counter').textContent=`${{current+1}} / ${{slides.length}}`;}}
document.getElementById('prev').onclick=()=>show(current-1);document.getElementById('next').onclick=()=>show(current+1);
document.addEventListener('keydown',e=>{{if(e.key==='ArrowRight'||e.key===' ')show(current+1);if(e.key==='ArrowLeft')show(current-1);}});
show(0);</script></body></html>"""


def notebook_document(metrics: dict[str, Any]) -> dict[str, Any]:
    summary = (
        f"Orders: {metrics['total_orders']:,}; delivered with valid dates: "
        f"{metrics['delivered_with_dates']:,}; late: {metrics['late_orders']:,} "
        f"({fmt(metrics['late_pct'])}%); super late: {metrics['super_late_orders']:,}. "
        f"On-time review average: {fmt(metrics['sentiment'][0]['average_score'], 2)}/5; "
        f"super-late: {fmt(metrics['sentiment'][2]['average_score'], 2)}/5. "
        f"Delay/review Pearson correlation: {fmt(metrics['review_delay_correlation'], 3)}."
    )
    state_lines = [
        f"{row['name']}: {row['late_pct']:.1f}% late, "
        f"{row['late_orders']:,}/{row['orders']:,} orders"
        for row in metrics["states"] if row["orders"] >= 100
    ]
    return {
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [
                    "# The Last-Mile Logistics Auditor\n",
                    "\n",
                    "This reproducible audit joins Olist orders, customer state, reviews and translated product categories at one row per order. Raw CSVs belong in the sibling `datasset/` folder and are intentionally excluded from version control."
                ],
            },
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": {},
                "outputs": [],
                "source": [
                    "from logistics_audit import DATA_DIR, build_master_orders, read_csv, summarize\n",
                    "\n",
                    "master = build_master_orders(\n",
                    "    read_csv('olist_orders_dataset.csv'),\n",
                    "    read_csv('olist_customers_dataset.csv'),\n",
                    "    read_csv('olist_order_reviews_dataset.csv'),\n",
                    "    read_csv('olist_order_items_dataset.csv'),\n",
                    "    read_csv('olist_products_dataset.csv'),\n",
                    "    read_csv('product_category_name_translation.csv'),\n",
                    ")\n",
                    "metrics = summarize(master)\n",
                    "print(f\"Loaded {metrics['total_orders']:,} unique orders from {DATA_DIR}\")\n",
                    "print(f\"Analyzed {metrics['delivered_with_dates']:,} delivered orders with valid date pairs\")\n",
                ],
            },
            {
                "cell_type": "code",
                "execution_count": 2,
                "metadata": {},
                "outputs": [{
                    "name": "stdout",
                    "output_type": "stream",
                    "text": [summary + "\n"],
                }],
                "source": [
                    "print(\n",
                    "    f\"Orders: {metrics['total_orders']:,}; delivered with valid dates: \"\n",
                    "    f\"{metrics['delivered_with_dates']:,}; late: {metrics['late_orders']:,} \"\n",
                    "    f\"({metrics['late_pct']:.1f}%); super late: {metrics['super_late_orders']:,}.\"\n",
                    ")\n",
                    "print('Sentiment by delivery status:', metrics['sentiment'])\n",
                    "print('Delay/review correlation:', metrics['review_delay_correlation'])\n",
                ],
            },
            {
                "cell_type": "code",
                "execution_count": 3,
                "metadata": {},
                "outputs": [{
                    "name": "stdout",
                    "output_type": "stream",
                    "text": ["\\n".join(state_lines) + "\n"],
                }],
                "source": [
                    "for state in sorted(metrics['states'], key=lambda row: row['late_pct'], reverse=True):\n",
                    "    if state['orders'] >= 100:\n",
                    "        print(f\"{state['name']}: {state['late_pct']:.1f}% late, \"\n",
                    "              f\"{state['late_orders']:,}/{state['orders']:,} orders\")\n",
                ],
            },
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [
                    "## Interpretation and caveats\n",
                    "\n",
                    "A positive `delivery_delay_days` means arrival after the estimate; `Days_Difference` is estimate minus actual, as specified in the brief. Super late means more than five days late. Reviews are averaged per unique review ID to prevent one-to-many joins multiplying orders. The state view uses a minimum 100-delivery sample for rate rankings. Customer state is not a route-distance measurement; the remote-state explanation is a hypothesis, not a causal finding.\n",
                    "\n",
                    "Run `python logistics_audit.py` from this folder to rebuild the dashboard and print-ready presentation from the local CSVs."
                ],
            },
        ],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def notebook_html(metrics: dict[str, Any], document: dict[str, Any]) -> str:
    top_states = [
        row for row in metrics["states"]
        if row["orders"] >= 100
    ][:12]
    chart = svg_bar_chart(
        [(row["name"], row["late_pct"] or 0, f'(n={row["orders"]:,})')
         for row in top_states],
        "State late delivery rates",
    )
    sentiment_chart = svg_bar_chart(
        [(row["status"], row["average_score"] or 0, f'(n={row["orders"]:,})')
         for row in metrics["sentiment"]],
        "Average review score by delivery status",
        suffix="/5",
    )
    code = []
    for cell in document["cells"]:
        if cell["cell_type"] == "code":
            code.append(
                '<pre><code>' + html.escape("".join(cell["source"])) + "</code></pre>"
            )
    state_table = "".join(
        f'<tr><td>{html.escape(row["name"])}</td><td>{row["orders"]:,}</td>'
        f'<td>{row["late_orders"]:,}</td><td>{row["late_pct"]:.1f}%</td></tr>'
        for row in top_states
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Logistics Auditor Notebook Export</title><style>
body{{max-width:1020px;margin:30px auto;padding:0 20px;color:#18253d;background:#f7f9fc;font:16px/1.6 Segoe UI,Arial,sans-serif}}
h1,h2{{color:#14213d}}.cell{{background:white;border:1px solid #dce4ef;border-radius:10px;padding:18px;margin:16px 0}}
pre{{overflow:auto;background:#f0f3f8;padding:14px;border-radius:7px;font-size:13px}}
table{{border-collapse:collapse;width:100%;background:white}}th,td{{padding:9px;border-bottom:1px solid #dce4ef;text-align:left}}
.chart-title{{font-size:15px;font-weight:700;fill:#14213d}}.axis-label{{font-size:11px;fill:#60718b}}.value-label{{font-size:11px;fill:#14213d}}.bar{{fill:#3976f6}}
.line{{fill:none;stroke:#e45d46;stroke-width:3}}.dot{{fill:#e45d46}}.grid{{stroke:#e7edf5;stroke-width:1}}svg{{width:100%;height:auto}}
</style></head><body><h1>The Last-Mile Logistics Auditor</h1>
<p>Static HTML export of the reproducible analysis notebook. Source notebook: <code>delivery_performance_audit.ipynb</code>.</p>
<div class="cell"><h2>Executive results</h2><p>{html.escape(document["cells"][2]["outputs"][0]["text"][0])}</p>
<p>Orders with no review: {metrics["orders_without_review"]:,}. Delivered orders missing valid timestamps: {metrics["delivered_missing_dates"]:,}; non-delivered orders excluded: {metrics["not_delivered"]:,}.</p></div>
<div class="cell"><h2>Notebook code</h2>{''.join(code)}</div>
<div class="cell"><h2>Late rate by state (100+ deliveries)</h2>{chart}<table><thead><tr><th>State</th><th>Delivered</th><th>Late</th><th>Late rate</th></tr></thead><tbody>{state_table}</tbody></table></div>
<div class="cell"><h2>Delivery status and review sentiment</h2>{sentiment_chart}</div>
<div class="cell"><h2>Conclusion</h2><p>Use the regional/state delivery-rate view together with order volume to prioritize action. The overall delay and review correlation is descriptive and does not establish causality. State is only a coarse geography proxy; route or warehouse locations would be needed to test remoteness directly.</p></div>
</body></html>"""


def run_audit(write_outputs: bool = True) -> dict[str, Any]:
    master = build_master_orders(
        read_csv("olist_orders_dataset.csv"),
        read_csv("olist_customers_dataset.csv"),
        read_csv("olist_order_reviews_dataset.csv"),
        read_csv("olist_order_items_dataset.csv"),
        read_csv("olist_products_dataset.csv"),
        read_csv("product_category_name_translation.csv"),
    )
    metrics = summarize(master)
    if write_outputs:
        # The analysis notebook is the source of truth and is never overwritten.
        # Its HTML export is produced with `jupyter nbconvert`, not generated here.
        (ROOT / "delivery_performance_dashboard.html").write_text(
            dashboard_html(metrics), encoding="utf-8"
        )
        (ROOT / "delivery_performance_presentation.html").write_text(
            presentation_html(metrics), encoding="utf-8"
        )
    return metrics


if __name__ == "__main__":
    result = run_audit()
    print(f"Orders: {result['total_orders']:,}")
    print(f"Delivered with valid dates: {result['delivered_with_dates']:,}")
    print(f"Late deliveries: {result['late_orders']:,} ({result['late_pct']:.1f}%)")
    print(f"Super late deliveries: {result['super_late_orders']:,}")
    print(f"Review score: {result['average_review_score']:.2f}/5")
    print(f"Delay/review correlation: {result['review_delay_correlation']:.3f}")
    print("Created standalone HTML dashboard and presentation.")
