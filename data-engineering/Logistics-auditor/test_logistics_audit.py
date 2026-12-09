import unittest

from logistics_audit import build_master_orders, summarize


class LogisticsAuditTests(unittest.TestCase):
    def setUp(self):
        self.orders = [
            {
                "order_id": "super", "customer_id": "c1", "order_status": "delivered",
                "order_delivered_customer_date": "2018-01-07T00:00:00",
                "order_estimated_delivery_date": "2018-01-01T00:00:00",
            },
            {
                "order_id": "late", "customer_id": "c2", "order_status": "delivered",
                "order_delivered_customer_date": "2018-01-06T00:00:00",
                "order_estimated_delivery_date": "2018-01-01T00:00:00",
            },
            {
                "order_id": "on-time", "customer_id": "c3", "order_status": "delivered",
                "order_delivered_customer_date": "2018-01-01T00:00:00",
                "order_estimated_delivery_date": "2018-01-01T00:00:00",
            },
            {
                "order_id": "missing", "customer_id": "c4", "order_status": "delivered",
                "order_delivered_customer_date": "",
                "order_estimated_delivery_date": "2018-01-01T00:00:00",
            },
            {
                "order_id": "cancelled", "customer_id": "c5", "order_status": "canceled",
                "order_delivered_customer_date": "",
                "order_estimated_delivery_date": "2018-01-01T00:00:00",
            },
        ]
        self.customers = [
            {"customer_id": f"c{i}", "customer_state": "SP"}
            for i in range(1, 6)
        ]
        self.reviews = [
            {"review_id": "r1", "order_id": "super", "review_score": "5"},
            {"review_id": "r2", "order_id": "super", "review_score": "1"},
            {"review_id": "r3", "order_id": "late", "review_score": "2"},
            {"review_id": "r4", "order_id": "on-time", "review_score": "5"},
        ]
        self.items = [
            {"order_id": "super", "product_id": "p1"},
            {"order_id": "super", "product_id": "p2"},
        ]
        self.products = [
            {"product_id": "p1", "product_category_name": "cama_mesa_banho"},
            {"product_id": "p2", "product_category_name": "cama_mesa_banho"},
        ]
        self.translations = [
            {
                "product_category_name": "cama_mesa_banho",
                "product_category_name_english": "bed_bath_table",
            }
        ]

    def make_master(self):
        return build_master_orders(
            self.orders, self.customers, self.reviews, self.items,
            self.products, self.translations,
        )

    def test_join_keeps_one_row_per_order_and_aggregates_reviews_and_categories(self):
        master = self.make_master()
        self.assertEqual(len(master), len(self.orders))
        super_late = next(row for row in master if row["order_id"] == "super")
        self.assertEqual(super_late["review_count"], 2)
        self.assertEqual(super_late["average_review_score"], 3.0)
        self.assertEqual(super_late["product_categories_english"], ["Bed Bath Table"])

    def test_signed_difference_and_delivery_bands(self):
        rows = {row["order_id"]: row for row in self.make_master()}
        self.assertEqual(rows["super"]["Days_Difference"], -6)
        self.assertEqual(rows["super"]["delivery_status"], "Super Late")
        self.assertEqual(rows["late"]["delivery_status"], "Late")
        self.assertEqual(rows["on-time"]["delivery_status"], "On Time")
        self.assertEqual(rows["missing"]["delivery_status"], "Missing Delivery Dates")
        self.assertEqual(rows["cancelled"]["delivery_status"], "Not Delivered")

    def test_same_day_delivery_after_midnight_estimate_is_on_time(self):
        order = {
            "order_id": "same-day", "customer_id": "c1", "order_status": "delivered",
            "order_delivered_customer_date": "2018-01-01 15:30:00",
            "order_estimated_delivery_date": "2018-01-01 00:00:00",
        }
        row = build_master_orders([order], self.customers, [], [], [], [])[0]
        self.assertEqual(row["Days_Difference"], 0)
        self.assertEqual(row["delivery_status"], "On Time")

    def test_summary_excludes_missing_dates_and_non_deliveries(self):
        result = summarize(self.make_master())
        self.assertEqual(result["delivered_with_dates"], 3)
        self.assertEqual(result["delivered_missing_dates"], 1)
        self.assertEqual(result["not_delivered"], 1)
        self.assertEqual(result["late_orders"], 2)
        self.assertEqual(result["super_late_orders"], 1)


if __name__ == "__main__":
    unittest.main()
