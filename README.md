# Commercial Property Insurance Analytics — SQL & Python

An end-to-end analytics project on a **Commercial Property** book of business, built the way a Business Analyst works on a policy administration system (PAS): define the data model, write the business questions, answer them in SQL and Python, and validate data quality against business rules (UAT-style).

> **Data note:** policy-level insurance data is confidential, so this project uses **synthetic data modeled after a PAS data model** (policy → coverage → endorsement → claim → payment). The generator is seeded, so results are fully reproducible.

## Data model

```mermaid
erDiagram
    INSUREDS ||--o{ POLICIES : holds
    POLICIES ||--|{ COVERAGES : includes
    POLICIES ||--o{ ENDORSEMENTS : "changed by"
    POLICIES ||--o{ CLAIMS : "triggers"
    CLAIMS   ||--o{ CLAIM_PAYMENTS : "paid through"
```

| Table | Grain | Key fields |
|---|---|---|
| `insureds` | 1 row per commercial account | industry, state |
| `policies` | 1 row per annual policy term | effective/expiration date, status, written premium, underwriter |
| `coverages` | 1 row per coverage on a policy | Building, Business Personal Property, Business Income; limit, deductible, premium |
| `endorsements` | 1 row per mid-term policy change | change type, effective date, premium change |
| `claims` | 1 row per claim | loss date, reported date, cause of loss, status, case reserve |
| `claim_payments` | 1 row per payment | payment date, amount |

**Volume:** 200 insureds · 654 policies (2022–2026, with renewals) · 1,581 coverages · 323 endorsements · 113 claims · 235 payments.

## Business questions answered (`sql/queries.sql`)

| # | Business question | SQL techniques |
|---|---|---|
| Q1 | How many policies and how much premium by status? | `GROUP BY`, aggregates |
| Q2 | Which industries drive the book? | `JOIN` |
| Q3 | **Loss ratio by industry, on an earned premium basis** | CTEs, `LEFT JOIN`, `COALESCE`, pro-rata earning |
| Q4 | Frequency and severity by cause of loss | subqueries, share of total |
| Q5 | Claims per 100 policies by policy year | `COUNT(DISTINCT)`, date functions |
| Q6 | Aging of open claims (claims backlog) | `CASE WHEN` buckets |
| Q7 | Top 10 accounts by incurred loss (renewal review) | `RANK() OVER` |
| Q8 | Endorsement activity and premium impact | aggregates |
| Q9 | Underwriter book comparison | `SUM() OVER ()` |
| Q10 | **Records that break business rules (defects)** | `UNION ALL` validation checks |

Incurred loss = paid + case reserve. Payments are aggregated per claim *before* joining to policies to avoid double counting.

## Key findings

- **Portfolio loss ratio: 69.2%** (earned basis, as of 2026-11-30).
- **Warehouse runs at 136%** — the only industry above 100%; flagged for underwriting review at renewal. Manufacturing is the most profitable segment (13%).
- **Water Damage is the most frequent cause (35% of claims), but Wind/Hail and Fire drive 82% of incurred loss** — a severity problem, not a frequency problem.
- **7 data-quality defects found across 3 business rules** (see below).

![Loss ratio by industry](output/loss_ratio_by_industry.png)
![Frequency vs severity](output/frequency_severity_by_cause.png)

## Business rules → acceptance criteria (Q10)

| Rule | Acceptance criteria | Defects found |
|---|---|---|
| A claim cannot be reported before the loss occurred | **Given** a claim, **when** it is saved, **then** reported date ≥ loss date | 3 |
| A loss must occur within the policy period | **Given** a claim on a policy, **when** it is created, **then** effective date ≤ loss date < expiration date | 2 |
| A closed claim cannot carry an open reserve | **Given** a claim, **when** status is set to Closed, **then** case reserve = 0 | 2 |

In a delivery project, each defect would be logged as a bug linked to the user story that owns the rule.

## Guidewire data mapping

[`docs/guidewire_data_mapping.md`](docs/guidewire_data_mapping.md) maps this data model to Guidewire PolicyCenter and ClaimCenter concepts (Account, PolicyPeriod, PolicyChange job, Coverage, Claim, Exposure, Reserve and Payment transactions), with a field-level source-to-target mapping, validation and reconciliation rules, and open questions for the business.

## Project structure

```
pc-insurance-sql/
├── sql/
│   ├── schema.sql          # data model (DDL)
│   └── queries.sql         # 10 business questions
├── python/
│   ├── generate_data.py    # synthetic data generator (seeded)
│   ├── run_sql.py          # runs queries.sql and prints results
│   └── analysis.py         # pandas analysis, charts, Excel summary
├── docs/
│   └── guidewire_data_mapping.md   # source-to-target mapping to Guidewire
├── output/                 # charts
└── requirements.txt
```

## How to run (Windows CMD)

```
python -m pip install -r requirements.txt
python python\generate_data.py
python python\run_sql.py
python python\run_sql.py 3
python python\analysis.py
```

Requires Python 3.10+. SQLite ships with Python, so no database install is needed.

## Author

**Efren Castillo Rocha** — P&C insurance analyst (commercial lines, claims analytics).
