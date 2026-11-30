-- Q1. Portfolio overview
-- Business question: How many policies do we have by status and how much premium do they represent?
SELECT status,
       COUNT(*)                      AS policies,
       ROUND(SUM(written_premium))   AS written_premium,
       ROUND(AVG(written_premium))   AS avg_premium
FROM policies
GROUP BY status
ORDER BY written_premium DESC;

-- Q2. Premium by industry
-- Business question: Which industries drive the book, and what is the average premium per policy?
SELECT i.industry,
       COUNT(p.policy_id)              AS policies,
       ROUND(SUM(p.written_premium))   AS written_premium,
       ROUND(AVG(p.written_premium))   AS avg_premium
FROM policies p
JOIN insureds i ON i.insured_id = p.insured_id
GROUP BY i.industry
ORDER BY written_premium DESC;

-- Q3. Loss ratio by industry (earned premium basis)
-- Business question: Which industries are profitable? Incurred = paid + case reserve; earned premium as of 2026-11-30.
WITH paid AS (                       -- 1 row per claim: avoids double counting when a claim has many payments
    SELECT claim_id, SUM(amount) AS paid
    FROM claim_payments
    GROUP BY claim_id
),
incurred AS (
    SELECT c.policy_id,
           SUM(COALESCE(pd.paid, 0) + c.case_reserve) AS incurred
    FROM claims c
    LEFT JOIN paid pd ON pd.claim_id = c.claim_id
    GROUP BY c.policy_id
),
earned AS (
    SELECT policy_id,
           written_premium * MIN(1.0,
               (julianday(MIN(expiration_date, '2026-11-30')) - julianday(effective_date))
             / (julianday(expiration_date) - julianday(effective_date))) AS earned_premium
    FROM policies
)
SELECT i.industry,
       ROUND(SUM(e.earned_premium))                                   AS earned_premium,
       ROUND(SUM(COALESCE(inc.incurred, 0)))                          AS incurred_loss,
       ROUND(100.0 * SUM(COALESCE(inc.incurred, 0)) / SUM(e.earned_premium), 1) AS loss_ratio_pct
FROM earned e
JOIN policies p      ON p.policy_id = e.policy_id
JOIN insureds i      ON i.insured_id = p.insured_id
LEFT JOIN incurred inc ON inc.policy_id = e.policy_id
GROUP BY i.industry
ORDER BY loss_ratio_pct DESC;

-- Q4. Frequency and severity by cause of loss
-- Business question: What causes the most claims, and which causes are the most expensive per claim?
WITH claim_cost AS (
    SELECT c.claim_id, c.cause_of_loss,
           c.case_reserve + COALESCE((SELECT SUM(amount) FROM claim_payments cp
                                      WHERE cp.claim_id = c.claim_id), 0) AS incurred
    FROM claims c
)
SELECT cause_of_loss,
       COUNT(*)                                                     AS claim_count,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM claims), 1)   AS pct_of_claims,
       ROUND(AVG(incurred))                                         AS avg_severity,
       ROUND(SUM(incurred))                                         AS total_incurred
FROM claim_cost
GROUP BY cause_of_loss
ORDER BY total_incurred DESC;

-- Q5. Claim frequency by policy year
-- Business question: Is claim frequency (claims per 100 policies) moving year over year?
SELECT strftime('%Y', p.effective_date)                          AS policy_year,
       COUNT(DISTINCT p.policy_id)                               AS policies,
       COUNT(c.claim_id)                                         AS claims,
       ROUND(100.0 * COUNT(c.claim_id) / COUNT(DISTINCT p.policy_id), 1) AS claims_per_100_policies
FROM policies p
LEFT JOIN claims c ON c.policy_id = p.policy_id
GROUP BY policy_year
ORDER BY policy_year;

-- Q6. Open claims aging
-- Business question: How long have open claims been open? (operational backlog for the claims team)
SELECT CASE
         WHEN julianday('2026-11-30') - julianday(reported_date) <= 30  THEN '1) 0-30 days'
         WHEN julianday('2026-11-30') - julianday(reported_date) <= 90  THEN '2) 31-90 days'
         WHEN julianday('2026-11-30') - julianday(reported_date) <= 180 THEN '3) 91-180 days'
         ELSE '4) 180+ days'
       END                         AS aging_bucket,
       COUNT(*)                    AS open_claims,
       ROUND(SUM(case_reserve))    AS outstanding_reserve
FROM claims
WHERE status IN ('Open', 'Reopened')
GROUP BY aging_bucket
ORDER BY aging_bucket;

-- Q7. Top 10 insureds by incurred loss (window function)
-- Business question: Which accounts generate the most losses? Candidates for underwriting review at renewal.
WITH insured_loss AS (
    SELECT i.name, i.industry,
           SUM(c.case_reserve + COALESCE((SELECT SUM(amount) FROM claim_payments cp
                                          WHERE cp.claim_id = c.claim_id), 0)) AS incurred,
           COUNT(c.claim_id) AS claims
    FROM claims c
    JOIN policies p ON p.policy_id = c.policy_id
    JOIN insureds i ON i.insured_id = p.insured_id
    GROUP BY i.insured_id
)
SELECT RANK() OVER (ORDER BY incurred DESC) AS rank,
       name, industry, claims,
       ROUND(incurred) AS incurred
FROM insured_loss
ORDER BY rank
LIMIT 10;

-- Q8. Endorsement (policy change) activity
-- Business question: What kind of mid-term changes do we process and what is their premium impact?
SELECT change_type,
       COUNT(*)                     AS endorsements,
       ROUND(SUM(premium_change))   AS total_premium_change,
       ROUND(AVG(premium_change))   AS avg_premium_change
FROM endorsements
GROUP BY change_type
ORDER BY endorsements DESC;

-- Q9. Underwriter performance (window function)
-- Business question: How does each underwriter's book compare? Share of total premium and claims per 100 policies.
WITH uw AS (
    SELECT p.underwriter,
           COUNT(DISTINCT p.policy_id) AS policies,
           SUM(p.written_premium)      AS premium,
           (SELECT COUNT(*) FROM claims c JOIN policies p2 ON p2.policy_id = c.policy_id
            WHERE p2.underwriter = p.underwriter) AS claims
    FROM policies p
    GROUP BY p.underwriter
)
SELECT underwriter, policies,
       ROUND(premium)                                          AS written_premium,
       ROUND(100.0 * premium / SUM(premium) OVER (), 1)        AS pct_of_book,
       ROUND(100.0 * claims / policies, 1)                     AS claims_per_100_policies
FROM uw
ORDER BY written_premium DESC;

-- Q10. Data quality checks (UAT-style validation)
-- Business question: Are there records that break business rules and should be logged as defects?
SELECT 'Reported before loss date' AS rule_broken, claim_number, loss_date, reported_date, status
FROM claims
WHERE reported_date < loss_date
UNION ALL
SELECT 'Loss outside policy period', c.claim_number, c.loss_date, c.reported_date, c.status
FROM claims c
JOIN policies p ON p.policy_id = c.policy_id
WHERE c.loss_date < p.effective_date OR c.loss_date >= p.expiration_date
UNION ALL
SELECT 'Closed claim with open reserve', claim_number, loss_date, reported_date, status
FROM claims
WHERE status = 'Closed' AND case_reserve > 0
ORDER BY rule_broken, claim_number;
