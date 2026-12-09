# The "Last Mile" Logistics Auditor — Submission

## A. Executive Summary

Of 96,470 delivered Olist orders, **6.8% arrived after the promised date** (6,534 late, 3,764 of them more than 5 days late), but the problem is **regional rather than nationwide**: the Northeast runs at **12.7% late, about double the 6.2% of the rest of Brazil**, led by Alagoas (21.4%), Maranhão (17.4%) and Sergipe (15.2%). Remoteness alone does not explain it: the most remote Amazon states (AM, RO, AP, AC) are under 4% late because their estimates are generously padded, so lateness follows **how realistic each corridor's promised date is**. Broken promises clearly hurt sentiment: average review scores are about **4.3/5 for on-time orders, 3.0 for 1–5 days late and 1.7 for super-late orders** (78% of super-late reviews are 1–2 stars). Veridi should recalibrate promised dates per destination corridor, starting with the Northeast and the high-volume RJ/BA corridors, and track late rate together with late volume.

## B. Project Links

| Deliverable | Link |
|---|---|
| **Notebook (Google Colab)** | [Open in Colab](https://colab.research.google.com/github/Danny-Mf/AmaliTech-DEG-Project-based-challenges/blob/main/data-engineering/Logistics-auditor/delivery_performance_audit.ipynb) · [`delivery_performance_audit.ipynb`](delivery_performance_audit.ipynb) |
| **Notebook export (HTML)** | [`delivery_performance_audit.html`](delivery_performance_audit.html) (all code, outputs and charts) |
| **Dashboard (Looker Studio, public)** | [Veridi Logistics – Last Mile Performance Dashboard](https://datastudio.google.com/reporting/9dd5a91d-4174-492a-b12a-cb1a15d92f39) |
| **Presentation (PDF)** | [`Last_Mile_Delivery_Audit_Presentation.pdf`](Last_Mile_Delivery_Audit_Presentation.pdf) |
| Supporting code | [`logistics_audit.py`](logistics_audit.py) (standard-library pipeline) · [`test_logistics_audit.py`](test_logistics_audit.py) (unit tests) |
| Dashboard data | [`dashboard_data/`](dashboard_data/) (aggregated CSVs exported by the notebook and loaded into Looker Studio) |

## C. Technical Explanation

### Data cleaning and modelling

- **Joins without duplication (Story 1):** `orders` is the central table (99,441 unique `order_id`s). Reviews are de-duplicated on `review_id` and aggregated to **one row per order** (mean score, review count) before joining on `order_id`; customers are joined on `customer_id` with pandas `validate="many_to_one"`. An assertion confirms the master table still has exactly 99,441 rows. Product categories are reduced to one row per order-category pair so items never multiply orders.
- **Delay calculation (Story 2):** `Days_Difference = order_estimated_delivery_date − order_delivered_customer_date`, measured in **calendar days**. Olist's estimates are midnight timestamps, so a parcel delivered at 15:00 on the promised day counts as on time rather than "0.6 days late". `delay_days = −Days_Difference`; statuses are **On Time** (≤ 0), **Late** (1–5 days) and **Super Late** (> 5 days).
- **Missing values:** 2,963 orders that never reached `delivered` (shipped, canceled, unavailable, invoiced, processing…) are flagged **Not Delivered**, and 8 delivered orders without a delivery timestamp are flagged **Missing Delivery Date**. Both groups are excluded from every delay rate. Delivered orders without a review are excluded only from the sentiment metrics.
- **Translation (Bonus):** Portuguese categories are mapped with `product_category_name_translation.csv`. The two categories missing from that file are mapped manually, and products with no category are labelled *Unknown*.
- **Validation:** the pandas notebook and the independent, unit-tested `logistics_audit.py` module produce identical delivery totals (96,470 analysed / 6,534 late / 3,764 super late). This is checked in the notebook.
- **Reproducibility:** all paths are relative. The CSVs go in `datasset/` or `dataset/` next to the notebook, or beside it. In Colab, the first cell mounts Google Drive only if the files are not already present. The raw dataset is **not** committed (see `.gitignore`).

### Candidate's Choice: rate-vs-volume state prioritisation

I added a **two-axis triage of every state**: late-delivery rate (service quality) against number of late orders (customer impact), split at the national late rate and the median late volume. It appears as a quadrant chart in the notebook and as a colour-coded prioritisation table in the dashboard.

**Why it matters to the business:** ranking states by late *percentage* alone pushes tiny markets such as Alagoas (397 orders) to the top, while ranking by late *count* alone mostly reflects population, with São Paulo first at 1,820 late orders despite a below-average 4.5% rate. The quadrant separates three different actions:

- **Fix first** (high rate and high volume: RJ, BA, CE, MA, ES, PE, PA, SC): the biggest improvement in reviews per intervention.
- **Process fix** (high rate, low volume: AL, SE, PI, PB, MS): small markets where the promised date or carrier corridor is clearly broken.
- **Scale watch** (low rate, high volume: SP, MG, RS, PR): good service where even a small slip affects many customers.

This turns "where is it worst?" into "where should operations start?", which is the decision the CEO actually needs to make.

### Limitations

Customer state is a proxy for distance, since route distances are not in the dataset. The delay–review relationship (Pearson ≈ −0.27, concentrated in late orders) is an association, not proof of causation.

---

# Project Brief: The "Last Mile" Logistics Auditor

**Client:** Veridi Logistics (Global E-Commerce Aggregator)
**Deliverable:** Public Dashboard, Code Notebook & Insight Presentation

---

## 1. Business Context

**Veridi Logistics** manages shipping for thousands of online sellers. Recently, the CEO has noticed a spike in negative customer reviews. She has a "gut feeling" that the problem isn't just that packages are late, but that the estimated delivery dates provided to customers are wildly inaccurate (i.e., we are over-promising and under-delivering).

She needs you to audit the delivery data to find the root cause. She specifically wants to know: **"Are we failing specific regions, or is this a nationwide problem?"**

Your job is to build a "Delivery Performance" audit tool that connects the dots between **Logistics Data** (when a package arrived) and **Customer Sentiment** (how they rated the experience).

## 2. The Data

You will use the **Olist E-Commerce Dataset**, a real commercial dataset from a Brazilian marketplace. This is a relational database dump, meaning the data is split across multiple CSV files.

- **Source:** [Kaggle - Olist Brazilian E-Commerce Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
- **Key Files to Use:**
  - `olist_orders_dataset.csv` (The central table)
  - `olist_order_reviews_dataset.csv` (Sentiment)
  - `olist_customers_dataset.csv` (Location)
  - `olist_products_dataset.csv` (Categories)

## 3. Tooling Requirements

You have the flexibility to choose your development environment:

- **Option A (Recommended):** Use a cloud-hosted notebook like **Google Colab**, or **Deepnote**, etc.
- **Option B:** Use a local **Jupyter Notebook** or **VS Code**.
  - _Condition:_ If you choose this, you must ensure your code is reproducible. Do not reference local file paths (e.g., `C:/Downloads/...`). Assume the dataset is in the same folder as your notebook.
- **Dashboarding:** The final output must be a **publicly accessible link** (e.g., Tableau Public, Google Looker Studio, Streamlit Cloud, or PowerBI Web, etc.).

---

## 4. User Stories & Acceptance Criteria

### Story 1: The Schema Builder

**As a** Data Engineer,
**I want** to join the Orders, Reviews, and Customers tables into a single master dataset,
**So that** I can analyze a customer's location and their review score in the same row.

- **Acceptance Criteria:**
  - Load the raw CSVs into your notebook.
  - Perform the correct joins (e.g., join Reviews to Orders on `order_id`, join Customers to Orders on `customer_id`).
  - **Check:** Ensure you don't accidentally duplicate rows (a common error with 1-to-many joins).

### Story 2: The "Real" Delay Calculator

**As a** Logistics Manager,
**I want** to know the difference between the "Estimated Delivery Date" and the "Actual Delivery Date,"
**So that** I can see how often we are lying to customers.

- **Acceptance Criteria:**
  - Create a new calculated column: `Days_Difference` = `order_estimated_delivery_date` - `order_delivered_customer_date`.
  - Classify orders into statuses: "On Time", "Late", and "Super Late" (> 5 days late).
  - Handle missing values: Some orders were never delivered (`order_status` = 'canceled' or 'unavailable'). These should be excluded or flagged separately.

### Story 3: The Geographic Heatmap

**As a** Regional Director,
**I want** to see which specific States (`customer_state`) have the highest percentage of late deliveries,
**So that** I can focus my repair efforts on the worst regions.

- **Acceptance Criteria:**
  - Calculate the % of late orders per State.
  - Visualize this on a map or a bar chart.
  - **Insight:** Identify if "Remote" states (far from the distribution center) are disproportionately affected.

### Story 4: The Sentiment Correlation

**As a** Customer Success Lead,
**I want** to see if late deliveries actually cause bad reviews,
**So that** I can prove to the CEO that logistics is the problem.

- **Acceptance Criteria:**
  - Create a visualization comparing "Delivery Delay (Days)" vs "Average Review Score (1-5)".
  - Show the average review score for "On Time" orders vs. "Late" orders.

---

## 5. Bonus User Story: The "Translation" Challenge

**As a** Global Analyst,
**I want** to see product categories in **English**, not Portuguese,
**So that** I can understand if "Furniture" is harder to ship than "Electronics".

- **Acceptance Criteria:**
  - The `product_category_name` is in Portuguese (e.g., `cama_mesa_banho`).
  - Use the `product_category_name_translation.csv` file included in the dataset (or create your own mapping) to translate these into English for your final dashboard.

---

## 6. The "Candidate's Choice" Challenge

**As a** Creative Problem Solver,
**I want** to include one extra feature or analysis that adds specific business value,
**So that** I can demonstrate my ability to think beyond the basic requirements.

- **Instructions:**
  - Add one more metric, chart, or drill-down.
  - **Requirement:** You must justify _why_ this feature matters to the business in your README.

---

## 7. Submission Guidelines

Please edit this `README.md` file in your forked repository to include the following three sections at the top:

### A. The Executive Summary

- A 3-5 sentence summary of your findings.

### B. Project Links

- **Link to Notebook:** (e.g., Google Colab, etc.). _Ensure sharing permissions are set to "Anyone with the link can view"._
- **Link to Dashboard:** (e.g., Tableau Public, etc.).
- **Link to Presentation:** A link to a short slide deck (PDF/PPT) AND (Optional) a 2-minute video walkthrough (YouTube) explaining your results.

### C. Technical Explanation

- Briefly explain how you handled the "Data Cleaning".
- Explain your "Candidate's Choice" addition.

**Important Note on Code Submission:**

- Upload your `.ipynb` notebook file to the repo.
- **Crucial:** Also upload an **HTML or PDF export** of your notebook so we can see your charts even if GitHub fails to render the notebook code.
- Once you are ready, please fill out the [Official Submission Form Here](https://forms.cloud.microsoft/e/CeQN2mCyUr) with your links

---

## 🛑 CRITICAL: Pre-Submission Checklist

**Before you submit your form, you MUST complete this checklist.**

> ⚠️ **WARNING:** If you miss any of these items, your submission will be flagged as "Incomplete" and you will **NOT** be invited to an interview.
>
> **We do not accept "permission error" excuses. Test your links in Incognito Mode.**

### 1. Repository & Code Checks

- [ ] **My GitHub Repo is Public.** (Open the link in a Private/Incognito window to verify).
- [ ] **I have uploaded the `.ipynb` notebook file.**
- [ ] **I have ALSO uploaded an HTML or PDF export** of the notebook.
- [ ] **I have NOT uploaded the massive raw dataset.** (Use `.gitignore` or just don't commit the CSV).
- [ ] **My code uses Relative Paths.**

### 2. Deliverable Checks

- [ ] **My Dashboard link is publicly accessible.** (No login required).
- [ ] **My Presentation link is publicly accessible.** (Permissions set to "Anyone with the link can view").
- [ ] **I have updated this `README.md` file** with my Executive Summary and technical notes.

### 3. Completeness

- [ ] I have completed **User Stories 1-4**.
- [ ] I have completed the **"Candidate's Choice"** challenge and explained it in the README.

**✅ Only when you have checked every box above, proceed to the submission form.**

---
