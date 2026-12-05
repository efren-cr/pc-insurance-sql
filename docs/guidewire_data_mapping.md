# Data Mapping: pc-insurance-sql → Guidewire InsuranceSuite

**Purpose:** map this project's simplified Commercial Property data model to the equivalent concepts in Guidewire PolicyCenter and ClaimCenter, document a field-level source-to-target mapping, and flag the gaps a real implementation or data conversion would need to resolve.

> **Note:** entity names below follow Guidewire's standard data model at a conceptual level. Exact entity, field and typelist names vary by product version, line-of-business configuration and each carrier's extensions, and would be confirmed against the client's data dictionary.

---

## 1. Conceptual mapping

| Project table | Guidewire app | Equivalent concept(s) | Key difference |
|---|---|---|---|
| `insureds` | PolicyCenter | **Account** + **Contact** (Company), linked to the policy as the primary named insured | Guidewire separates the account (customer relationship) from the contact (the legal entity) and the role it plays on each policy |
| `policies` | PolicyCenter | **Policy** + **PolicyPeriod** | One Policy has many PolicyPeriods: one per term, plus a new version for every transaction (job) bound on that term |
| `coverages` | PolicyCenter | **Commercial Property line** → **Location** → **Building** → **Coverage** + **Coverage terms** | Coverages attach at building level, not policy level; limit and deductible are separate coverage terms |
| `endorsements` | PolicyCenter | **Job** of subtype **PolicyChange** | A policy change creates a new PolicyPeriod version with its own edit effective date; the premium change is the difference between versions |
| `claims` | ClaimCenter | **Claim** + **Exposure** | One claim can have several exposures (e.g., building damage + business income); the coverage link lives on the exposure |
| `claim_payments` | ClaimCenter | **Payment** transactions (issued through **Checks**) | Payments are financial transactions against a reserve line (exposure + cost type + cost category) |
| `claims.case_reserve` | ClaimCenter | **Reserve** transactions | The open reserve is calculated from reserve and payment transactions, not stored as one number |

```mermaid
flowchart LR
  subgraph PC[PolicyCenter]
    A[Account] --> P[Policy] --> PP[PolicyPeriod]
    PP --> L[CP Line] --> LO[Location] --> B[Building] --> C[Coverage + terms]
    J[Job: Submission / PolicyChange / Renewal / Cancellation] -.creates.-> PP
  end
  subgraph CC[ClaimCenter]
    CL[Claim] --> E[Exposure] --> RL[Reserve line] --> T[Transactions: Reserve / Payment]
  end
  PP -.policy snapshot.-> CL
```

---

## 2. Source-to-target mapping (field level)

### 2.1 Policies → PolicyPeriod

| Source field | Target (conceptual) | Transformation rule |
|---|---|---|
| `policy_number` | PolicyPeriod.PolicyNumber | Direct; must be unique per policy, repeated across its periods |
| `insured_id` | Account / primary named insured | Lookup to converted Account; reject if not found |
| `effective_date` | PolicyPeriod.PeriodStart | Direct (date) |
| `expiration_date` | PolicyPeriod.PeriodEnd | Direct; rule: PeriodEnd > PeriodStart |
| `status` | Derived | Not stored as-is. *In Force / Expired* derive from period dates vs. as-of date; *Cancelled* requires a **Cancellation** job with cancellation date and reason |
| `written_premium` | Sum of premium transactions on the period | Reconcile: converted total must equal source total per policy |
| `underwriter` | User role assignment (Underwriter) on the policy/job | Lookup to Guidewire user; unmatched names go to a default queue + exception report |

### 2.2 Coverages → Coverage + coverage terms

| Source field | Target (conceptual) | Transformation rule |
|---|---|---|
| `coverage_type` | Coverage pattern on the Building (Building, Business Personal Property, Business Income) | Code mapping table from source text to coverage pattern |
| `limit_amount` | Limit coverage term | Direct; must be > 0 |
| `deductible` | Deductible coverage term | Map to an allowed option value; flag non-standard amounts |
| `premium` | Premium cost/transaction for that coverage | Reconcile sum of coverages = policy premium |
| *(missing)* | Location + Building | **Gap:** source has no locations/buildings. Default one location and one building per policy, or request the schedule of locations from the business |

### 2.3 Endorsements → PolicyChange job

| Source field | Target (conceptual) | Transformation rule |
|---|---|---|
| `policy_id` | Policy being changed | Lookup |
| `change_type` | Change reason + the actual data changed in the new version | **Gap:** source stores only a label; Guidewire needs the before/after values (e.g., new limit, new location) |
| `effective_date` | Job edit effective date | Rule: within the policy period |
| `premium_change` | Difference in premium between PolicyPeriod versions | Reconcile against source |

### 2.4 Claims → Claim + Exposure

| Source field | Target (conceptual) | Transformation rule |
|---|---|---|
| `claim_number` | Claim.ClaimNumber | Direct; unique |
| `policy_id` | Claim policy (snapshot of the verified policy) | Lookup by policy number + loss date to the PolicyPeriod in force |
| `coverage_type` | Exposure coverage | One exposure per claim in this model |
| `loss_date` | Claim.LossDate | Rule: within the policy period |
| `reported_date` | Claim.ReportedDate | Rule: ≥ loss date |
| `cause_of_loss` | Loss cause (typelist) | Code mapping table: Fire, Water Damage, Wind/Hail, Theft, Vandalism → client typelist codes |
| `status` | Claim state (open/closed); reopen tracked with a reason | *Reopened* maps to open + reopen reason |
| `case_reserve` | Reserve transactions on the exposure's reserve line | Create an opening reserve so that open reserve = source value |

### 2.5 Claim payments → Payment transactions

| Source field | Target (conceptual) | Transformation rule |
|---|---|---|
| `claim_id` | Exposure / reserve line | Lookup; reject orphans |
| `payment_date` | Transaction / check issue date | Rule: ≥ reported date |
| `amount` | Payment amount | Rule: > 0; reconcile total paid per claim |
| *(missing)* | Cost type, cost category, payee | **Gap:** default to claim cost / indemnity; payee details required from the business |

---

## 3. Validation and reconciliation rules

These rules turn into SQL checks (see Q10 in `sql/queries.sql`) and into UAT test cases.

| # | Rule | Check | Result on this dataset |
|---|---|---|---|
| R1 | Reported date ≥ loss date | `reported_date < loss_date` | 3 defects |
| R2 | Loss date within policy period | `loss_date` outside `[effective, expiration)` | 2 defects |
| R3 | Closed claim has no open reserve | `status = 'Closed' AND case_reserve > 0` | 2 defects |
| R4 | No orphan records | LEFT JOIN to parent `IS NULL` | 0 |
| R5 | Unique business keys | `GROUP BY key HAVING COUNT(*) > 1` | 0 |
| R6 | Premium reconciles | Σ coverage premium = policy premium | Pass |
| R7 | Record counts reconcile | Source count = converted count, per entity | To run post-load |

Records that fail a rule go to an exception report and are logged as defects linked to the user story that owns the rule.

---

## 4. Open questions for the business

1. Where does the schedule of locations and buildings come from? (Needed for the CP line structure.)
2. For historical endorsements, do we convert every version, or only the current term with its latest version?
3. How should cancelled policies be represented: full cancellation history, or the final state only?
4. What are the client's loss cause and cost category typelist codes?
5. Are reopened claims converted with their full transaction history, or only the current open reserve?
6. Which defects from R1–R3 should be fixed at source before conversion vs. corrected in Guidewire after load?

---

## 5. Worked example: two claims, end to end

### CL-2026-00039: passes all rules

| Source value | Target in ClaimCenter | Rule | Result |
|---|---|---|---|
| `CL-2026-00039` | Claim number | Unique | ✅ |
| `CP-2025-00233` (2025-11-15 → 2026-11-15) | Claim policy snapshot | Policy exists | ✅ |
| Loss date `2026-06-19` | Claim loss date | Within policy period | ✅ |
| Reported date `2026-07-08` | Claim reported date | ≥ loss date | ✅ |
| `Building` | Exposure coverage | Coverage exists on policy | ✅ |
| `Wind/Hail` | Loss cause typelist | Mapped to client code | ✅ |
| `Open`, reserve `27,607` | Claim state + reserve transaction on the exposure | Open claims may carry reserve | ✅ |
| Paid `2,951` | Payment transactions | Amount > 0 | ✅ |

One source row becomes three levels in ClaimCenter: **Claim** (general data), **Exposure** (coverage claimed against) and **Transactions** (reserve and payments).

### CL-2024-00007: fails R1

| Field | Value |
|---|---|
| Policy period | 2023-11-11 → 2024-11-11 |
| Loss date | 2024-10-30 (within period: coverage is fine) |
| Reported date | **2024-10-27: reported 3 days before the loss occurred** |
| Status / paid | Closed, 46,441 paid |

**Treatment:** the claim is **not dropped**. Closed claims are still converted: they feed loss runs, actuarial reserving and loss triangles, they can be reopened, and excluding them would break the paid-loss reconciliation (46,441 missing). Instead:

1. Log it on the exception report as a defect against R1, linked to the owning user story.
2. Ask the business which date is correct. The BA does not invent the fix.
3. Agree whether it is corrected at source before conversion or in Guidewire after load (open question 6).
