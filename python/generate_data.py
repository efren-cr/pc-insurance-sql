r"""
generate_data.py
Genera datos sinteticos de Commercial Property y los carga en data/insurance.db
Uso (desde la carpeta del proyecto):  python python\generate_data.py
"""
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

random.seed(42)                      # misma semilla = mismos datos cada vez
ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "insurance.db"
SCHEMA = ROOT / "sql" / "schema.sql"
AS_OF = date(2026, 11, 30)           # fecha de corte del analisis

INDUSTRIES = {                       # industria: tasa base por cada $100 de limite
    "Office": 0.12, "Retail": 0.18, "Warehouse": 0.22,
    "Manufacturing": 0.30, "Restaurant": 0.35,
}
STATES = ["TX", "FL", "CA", "NY", "IL", "PA", "GA", "NC", "OH", "NJ"]
UNDERWRITERS = ["A. Smith", "J. Lee", "M. Garcia", "R. Patel"]
CAUSES = {                           # causa: (peso de frecuencia, severidad mediana)
    "Water Damage": (40, 20_000), "Wind/Hail": (25, 40_000),
    "Theft": (15, 12_000), "Vandalism": (10, 8_000), "Fire": (10, 110_000),
}
ENDORSEMENTS = ["Add Location", "Increase Limit", "Change Deductible", "Add Additional Insured"]
NAME_A = ["Summit", "Harbor", "Pioneer", "Granite", "Blue Ridge", "Lakeside", "Redwood",
          "Atlas", "Keystone", "Silverline", "Northstar", "Cedar", "Ironwood", "Bayview"]
NAME_B = {"Office": "Partners", "Retail": "Outfitters", "Warehouse": "Logistics",
          "Manufacturing": "Industries", "Restaurant": "Grill"}


def rand_date(start, end):
    return start + timedelta(days=random.randint(0, (end - start).days))


def money(x):
    return round(x, 2)


def main():
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA.read_text(encoding="utf-8"))   # recrea las tablas vacias
    cur = con.cursor()

    policy_id = claim_id = 0
    counts = {"insureds": 0, "policies": 0, "coverages": 0, "endorsements": 0,
              "claims": 0, "claim_payments": 0}

    # ---------- 1. INSUREDS ----------
    for insured_id in range(1, 201):
        industry = random.choice(list(INDUSTRIES))
        name = f"{random.choice(NAME_A)} {NAME_B[industry]} {insured_id:03d} LLC"
        first_eff = rand_date(date(2022, 1, 1), date(2025, 6, 30))
        cur.execute("INSERT INTO insureds VALUES (?,?,?,?,?)",
                    (insured_id, name, industry, random.choice(STATES),
                     (first_eff - timedelta(days=random.randint(10, 60))).isoformat()))
        counts["insureds"] += 1

        # ---------- 2. POLICIES (vigencia anual + renovaciones) ----------
        eff = first_eff
        building_limit = random.randrange(500_000, 10_000_001, 50_000)
        while eff <= AS_OF:
            policy_id += 1
            exp = eff.replace(year=eff.year + 1) if not (eff.month == 2 and eff.day == 29) \
                else date(eff.year + 1, 3, 1)
            cancelled = random.random() < 0.05
            status = "Cancelled" if cancelled else ("Expired" if exp <= AS_OF else "In Force")
            uw = random.choice(UNDERWRITERS)

            # ---------- 3. COVERAGES ----------
            rate = INDUSTRIES[industry] * random.uniform(0.8, 1.25)
            covs = [("Building", building_limit)]
            if random.random() < 0.85:
                covs.append(("Business Personal Property", round(building_limit * random.uniform(0.1, 0.4), -3)))
            if random.random() < 0.55:
                covs.append(("Business Income", round(building_limit * random.uniform(0.1, 0.25), -3)))
            deductible = random.choice([2_500, 5_000, 10_000, 25_000])
            total_prem = 0
            for cov_type, limit in covs:
                prem = money(limit / 100 * rate * (0.6 if cov_type == "Business Income" else 1))
                total_prem += prem
                cur.execute("INSERT INTO coverages (policy_id, coverage_type, limit_amount, deductible, premium) "
                            "VALUES (?,?,?,?,?)", (policy_id, cov_type, limit, deductible, prem))
                counts["coverages"] += 1

            cur.execute("INSERT INTO policies VALUES (?,?,?,?,?,?,?,?)",
                        (policy_id, f"CP-{eff.year}-{policy_id:05d}", insured_id, eff.isoformat(),
                         exp.isoformat(), status, money(total_prem), uw))
            counts["policies"] += 1

            # ---------- 4. ENDORSEMENTS (cambios de poliza a mitad de vigencia) ----------
            if random.random() < 0.30:
                for _ in range(random.randint(1, 2)):
                    end_date = rand_date(eff + timedelta(days=15), min(exp, AS_OF) - timedelta(days=1)) \
                        if min(exp, AS_OF) - eff > timedelta(days=20) else eff
                    ctype = random.choice(ENDORSEMENTS)
                    change = {"Add Location": random.uniform(800, 6000),
                              "Increase Limit": random.uniform(300, 3000),
                              "Change Deductible": random.uniform(-1500, -200),
                              "Add Additional Insured": random.uniform(50, 250)}[ctype]
                    cur.execute("INSERT INTO endorsements (policy_id, change_type, effective_date, premium_change) "
                                "VALUES (?,?,?,?)", (policy_id, ctype, end_date.isoformat(), money(change)))
                    counts["endorsements"] += 1

            # ---------- 5. CLAIMS + PAYMENTS ----------
            n_claims = random.choices([0, 1, 2, 3], weights=[84, 12, 3, 1])[0]
            last_day = min(exp, AS_OF) - timedelta(days=1)
            for _ in range(n_claims if last_day > eff else 0):
                claim_id += 1
                cause = random.choices(list(CAUSES), weights=[w for w, _ in CAUSES.values()])[0]
                loss = rand_date(eff, last_day)
                reported = min(loss + timedelta(days=int(random.expovariate(1 / 12))), AS_OF)
                cov_type, limit = random.choice(covs)
                severity = min(random.lognormvariate(0, 0.9) * CAUSES[cause][1], limit) - deductible
                severity = max(severity, 500)
                age_days = (AS_OF - reported).days
                p_closed = min(0.95, age_days / 365)
                st = "Closed" if random.random() < p_closed else "Open"
                if st == "Closed" and random.random() < 0.04:
                    st = "Reopened"
                paid_share = 1.0 if st == "Closed" else random.uniform(0, 0.6)
                reserve = 0 if st == "Closed" else money(severity * (1 - paid_share))
                cur.execute("INSERT INTO claims VALUES (?,?,?,?,?,?,?,?,?)",
                            (claim_id, f"CL-{loss.year}-{claim_id:05d}", policy_id, cov_type,
                             loss.isoformat(), reported.isoformat(), cause, st, reserve))
                counts["claims"] += 1
                to_pay = severity * paid_share
                n_pay = random.randint(1, 3) if to_pay > 0 else 0
                for i in range(n_pay):
                    pay_date = min(reported + timedelta(days=random.randint(10, 120) * (i + 1)), AS_OF)
                    cur.execute("INSERT INTO claim_payments (claim_id, payment_date, amount) VALUES (?,?,?)",
                                (claim_id, pay_date.isoformat(), money(to_pay / n_pay)))
                    counts["claim_payments"] += 1

            if cancelled:
                break                 # una poliza cancelada no se renueva
            eff = exp

    # ---------- 6. ERRORES DE DATOS A PROPOSITO (para las queries de validacion / UAT) ----------
    ids = [r[0] for r in cur.execute("SELECT claim_id FROM claims ORDER BY claim_id")]
    # a) fecha de reporte ANTES de la fecha de perdida
    for cid in ids[5:8]:
        cur.execute("UPDATE claims SET reported_date = date(loss_date, '-3 days') WHERE claim_id = ?", (cid,))
    # b) perdida FUERA de la vigencia de la poliza
    for cid in ids[20:22]:
        cur.execute("""UPDATE claims SET loss_date = (SELECT date(p.effective_date, '-10 days')
                       FROM policies p WHERE p.policy_id = claims.policy_id) WHERE claim_id = ?""", (cid,))
    # c) claim cerrado que todavia tiene reserva
    for cid in ids[40:42]:
        cur.execute("UPDATE claims SET status = 'Closed', case_reserve = 15000 WHERE claim_id = ?", (cid,))

    con.commit()
    con.close()
    print(f"Base creada en: {DB}")
    for table, n in counts.items():
        print(f"  {table:<15} {n:>6} filas")


if __name__ == "__main__":
    main()
