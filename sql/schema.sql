-- Commercial Property: esquema simplificado tipo PAS (PolicyCenter / ClaimCenter)
DROP TABLE IF EXISTS claim_payments;
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS endorsements;
DROP TABLE IF EXISTS coverages;
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS insureds;

CREATE TABLE insureds (
  insured_id    INTEGER PRIMARY KEY,
  name          TEXT NOT NULL,
  industry      TEXT NOT NULL,   -- Retail, Manufacturing, Office, Warehouse, Restaurant
  state         TEXT NOT NULL,
  created_date  TEXT NOT NULL
);

CREATE TABLE policies (
  policy_id       INTEGER PRIMARY KEY,
  policy_number   TEXT NOT NULL UNIQUE,
  insured_id      INTEGER NOT NULL REFERENCES insureds(insured_id),
  effective_date  TEXT NOT NULL,
  expiration_date TEXT NOT NULL,
  status          TEXT NOT NULL CHECK (status IN ('In Force','Expired','Cancelled')),
  written_premium REAL NOT NULL,
  underwriter     TEXT NOT NULL
);

CREATE TABLE coverages (
  coverage_id    INTEGER PRIMARY KEY,
  policy_id      INTEGER NOT NULL REFERENCES policies(policy_id),
  coverage_type  TEXT NOT NULL,  -- Building, Business Personal Property, Business Income
  limit_amount   REAL NOT NULL,
  deductible     REAL NOT NULL,
  premium        REAL NOT NULL
);

CREATE TABLE endorsements (
  endorsement_id INTEGER PRIMARY KEY,
  policy_id      INTEGER NOT NULL REFERENCES policies(policy_id),
  change_type    TEXT NOT NULL,  -- Add Location, Increase Limit, Change Deductible, Add Insured
  effective_date TEXT NOT NULL,
  premium_change REAL NOT NULL
);

CREATE TABLE claims (
  claim_id       INTEGER PRIMARY KEY,
  claim_number   TEXT NOT NULL UNIQUE,
  policy_id      INTEGER NOT NULL REFERENCES policies(policy_id),
  coverage_type  TEXT NOT NULL,
  loss_date      TEXT NOT NULL,
  reported_date  TEXT NOT NULL,
  cause_of_loss  TEXT NOT NULL,  -- Fire, Water Damage, Wind/Hail, Theft, Vandalism
  status         TEXT NOT NULL CHECK (status IN ('Open','Closed','Reopened')),
  case_reserve   REAL NOT NULL DEFAULT 0
);

CREATE TABLE claim_payments (
  payment_id   INTEGER PRIMARY KEY,
  claim_id     INTEGER NOT NULL REFERENCES claims(claim_id),
  payment_date TEXT NOT NULL,
  amount       REAL NOT NULL
); 	