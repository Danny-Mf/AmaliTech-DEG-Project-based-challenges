# The "Last Mile" Logistics Auditor

Delivery-performance audit for **Veridi Logistics** on the Olist Brazilian E-Commerce dataset. It answers the CEO's question: *"Are we failing specific regions, or is this a nationwide problem?"*

## A. Executive Summary

Of 96,470 delivered orders, **6.8% arrived after the promised date** (6,534 late, 3,764 of them more than 5 days late). The problem is **regional rather than nationwide**: the Northeast is late **12.7%** of the time, about double the **6.2%** for the rest of Brazil, with Alagoas (21.4%), Maranhão (17.4%) and Sergipe (15.2%) the worst states. Remoteness alone does not explain this. The most remote Amazon states (AM, RO, AP, AC) are under 4% late because their delivery estimates are generously padded, so lateness follows **how realistic each corridor's promised date is**. Broken promises clearly hurt customer sentiment: the average review is about **4.3/5 when the promise is kept, 3.0 when 1–5 days late and 1.7 when more than 5 days late**, and most super-late orders get 1–2 stars. Veridi should recalibrate promised dates per destination corridor, starting with the Northeast and the high-volume RJ and BA corridors, and track late rate together with late-order volume.

## B. Project Links

| Deliverable | Link |
|---|---|
| **Notebook (Google Colab)** | [Open in Colab](https://colab.research.google.com/github/Danny-Mf/AmaliTech-DEG-Project-based-challenges/blob/main/data-engineering/Logistics-auditor/delivery_performance_audit.ipynb) |
| **Notebook export (HTML)** | [`delivery_performance_audit.html`](delivery_performance_audit.html) |
| **Dashboard (Looker Studio)** | [Veridi Logistics – Last Mile Performance Dashboard](https://datastudio.google.com/reporting/9dd5a91d-4174-492a-b12a-cb1a15d92f39) |
| **Presentation (PDF)** | [`Last_Mile_Delivery_Audit_Presentation.pdf`](Last_Mile_Delivery_Audit_Presentation.pdf) |

## C. Technical Explanation

### Data cleaning

- **Joins without duplicated rows (Story 1):** `orders` is the central table, with 99,441 unique `order_id`s. Reviews are de-duplicated on `review_id` and aggregated to **one row per order** (mean score and review count) before joining on `order_id`. Customers are joined on `customer_id` with pandas `validate="many_to_one"`. An assertion confirms the master table still has exactly 99,441 rows. Product categories are reduced to one row per order and category, so order items never multiply orders.
- **Delay calculation (Story 2):** `Days_Difference = order_estimated_delivery_date − order_delivered_customer_date`, measured in **calendar days**. Olist's estimates are midnight timestamps, so a parcel delivered at 15:00 on the promised day counts as on time rather than "0.6 days late". Orders are classified as **On Time** (on or before the promised date), **Late** (1–5 days late) or **Super Late** (more than 5 days late).
- **Missing values:** the 2,963 orders that never reached `delivered` status (shipped, canceled, unavailable, invoiced, processing and so on) are flagged **Not Delivered**. The 8 delivered orders with no delivery timestamp are flagged **Missing Delivery Date**. Both groups are excluded from every delay metric. Delivered orders without a review are excluded only from the sentiment metrics.
- **Translation (Bonus):** Portuguese category names are mapped to English with `product_category_name_translation.csv`. The two categories missing from that file are mapped manually, and products without a category are labelled *Unknown*.
- **Validation:** an independent, unit-tested standard-library implementation (`logistics_audit.py`) produces the same delivery totals as the pandas notebook. The notebook checks this match with an assertion.

### Candidate's Choice: rate-vs-volume state prioritisation

Every state is plotted on two axes: **late-delivery rate** (service quality) against **number of late orders** (customer impact). The chart is split at the national late rate and at the median late-order volume. It appears as a quadrant chart in the notebook and as a colour-coded prioritisation table on page 2 of the dashboard.

**Why it matters:** ranking states by late *percentage* alone puts small markets such as Alagoas (397 orders) at the top. Ranking by late *count* alone mostly reflects population: São Paulo has the most late orders (1,820) despite a below-average 4.5% late rate. Combining the two gives operations a clear order of action:

| Quadrant | States | Action |
|---|---|---|
| Fix first (high rate, high volume) | RJ, BA, CE, MA, ES, PE, PA, SC | Largest gain in customer satisfaction per intervention |
| Process fix (high rate, low volume) | AL, SE, PI, PB, MS | Promise or carrier corridor clearly broken in a small market |
| Scale watch (low rate, high volume) | SP, MG, RS, PR | Good service, but any slip affects many customers |

---

## User Stories Coverage

| Requirement | Where it is implemented |
|---|---|
| Story 1 – Schema Builder | Notebook §1: joins, cardinality validation, duplicate check |
| Story 2 – "Real" Delay Calculator | Notebook §2: `Days_Difference`, delivery statuses, missing-value flags, delay histogram |
| Story 3 – Geographic Heatmap | Notebook §3 and dashboard page 1: late % by state and region, remote-state analysis |
| Story 4 – Sentiment Correlation | Notebook §4 and dashboard page 1: review score by status and by delay band, correlation |
| Bonus – Translation | Notebook §5 and dashboard page 2: late rate by English product category |
| Candidate's Choice | Notebook §6 and dashboard page 2: rate-vs-volume state prioritisation |

## How to Run

1. Download the [Olist dataset from Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and put the CSVs in a `datasset/` (or `dataset/`) folder next to the notebook. The raw data is not committed to this repository.
2. Install the dependencies: `pip install -r requirements.txt`
3. Run `delivery_performance_audit.ipynb` from top to bottom. All paths are relative. In Google Colab, the first cell mounts Google Drive only when the CSVs are not already available.
4. Optional checks:
   - `python logistics_audit.py` prints the headline metrics.
   - `python -m unittest test_logistics_audit` runs the unit tests.

## Repository Structure

```
Logistics-auditor/
├── README.md
├── delivery_performance_audit.ipynb        # analysis notebook (Stories 1-4, bonus, candidate's choice)
├── delivery_performance_audit.html         # HTML export of the executed notebook
├── Last_Mile_Delivery_Audit_Presentation.pdf
├── logistics_audit.py                      # standard-library pipeline used for cross-validation
├── test_logistics_audit.py                 # unit tests for joins, delay logic and exclusions
├── dashboard_data/                         # aggregated tables loaded into Looker Studio
├── requirements.txt
└── .gitignore                              # keeps the raw Kaggle CSVs out of version control
```

## Limitations

- Customer state is a proxy for distance, since route distances are not in the dataset.
- The relationship between delay and review score is an association, not proof of causation. The Pearson correlation is about −0.27, and the effect is concentrated in late orders.
