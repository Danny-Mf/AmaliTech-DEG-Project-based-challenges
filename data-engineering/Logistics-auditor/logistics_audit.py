"""Reproducible, standard-library-only Olist logistics audit.

Builds one row per order (Story 1), computes calendar-day `Days_Difference` and
delivery status (Story 2), and summarises late rates by state, region and
English product category plus review sentiment (Stories 3-4 and the bonus).
The notebook cross-checks its pandas results against this module.

Run from this folder:  python logistics_audit.py
"""

from __future__ import annotations

import csv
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


def run_audit() -> dict[str, Any]:
    """Load the raw Olist CSVs from DATA_DIR and return the audit metrics."""
    master = build_master_orders(
        read_csv("olist_orders_dataset.csv"),
        read_csv("olist_customers_dataset.csv"),
        read_csv("olist_order_reviews_dataset.csv"),
        read_csv("olist_order_items_dataset.csv"),
        read_csv("olist_products_dataset.csv"),
        read_csv("product_category_name_translation.csv"),
    )
    return summarize(master)


if __name__ == "__main__":
    result = run_audit()
    print(f"Orders: {result['total_orders']:,}")
    print(f"Delivered with valid dates: {result['delivered_with_dates']:,}")
    print(f"Late deliveries: {result['late_orders']:,} ({result['late_pct']:.1f}%)")
    print(f"Super late deliveries: {result['super_late_orders']:,}")
    print(f"Average review score: {result['average_review_score']:.2f}/5")
    print(f"Delay/review correlation: {result['review_delay_correlation']:.3f}")
    worst = result["highest_rate_state"]
    print(f"Highest late rate (100+ orders): {worst['name']} ({worst['late_pct']:.1f}%)")
