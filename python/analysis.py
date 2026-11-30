r"""
analysis.py
Analisis del portafolio con pandas: loss ratio, frecuencia/severidad y reporting lag.
Genera graficos en output\ (para el README) y un resumen en Excel.
Uso:  python python\analysis.py
"""
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                # guarda los graficos sin abrir ventanas
import matplotlib.pyplot as plt
import matplotlib.ticker
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "insurance.db"
OUT = ROOT / "output"
AS_OF = pd.Timestamp("2026-11-30")


def load():
    con = sqlite3.connect(DB)
    t = {name: pd.read_sql(f"SELECT * FROM {name}", con)
         for name in ["insureds", "policies", "claims", "claim_payments"]}
    con.close()
    for col in ["effective_date", "expiration_date"]:
        t["policies"][col] = pd.to_datetime(t["policies"][col])
    for col in ["loss_date", "reported_date"]:
        t["claims"][col] = pd.to_datetime(t["claims"][col])
    return t


def build_claims(t):
    """1 fila por claim con su incurred = pagado + reserva."""
    paid = t["claim_payments"].groupby("claim_id", as_index=False)["amount"].sum()
    c = t["claims"].merge(paid, on="claim_id", how="left").fillna({"amount": 0})
    c["incurred"] = c["amount"] + c["case_reserve"]
    c["report_lag_days"] = (c["reported_date"] - c["loss_date"]).dt.days
    return c


def earned_premium(p):
    """Prima devengada a la fecha de corte (pro rata por dias)."""
    term = (p["expiration_date"] - p["effective_date"]).dt.days
    elapsed = (p["expiration_date"].clip(upper=AS_OF) - p["effective_date"]).dt.days.clip(lower=0)
    return p["written_premium"] * (elapsed / term).clip(upper=1)


def main():
    OUT.mkdir(exist_ok=True)
    t = load()
    claims = build_claims(t)
    pol = t["policies"].merge(t["insureds"][["insured_id", "industry"]], on="insured_id")
    pol["earned_premium"] = earned_premium(pol)
    pol["policy_year"] = pol["effective_date"].dt.year

    inc_by_policy = claims.groupby("policy_id", as_index=False)["incurred"].sum()
    pol = pol.merge(inc_by_policy, on="policy_id", how="left").fillna({"incurred": 0})

    # ---------- 1. Loss ratio por industria ----------
    lr_ind = pol.groupby("industry")[["earned_premium", "incurred"]].sum()
    lr_ind["loss_ratio_pct"] = 100 * lr_ind["incurred"] / lr_ind["earned_premium"]
    lr_ind = lr_ind.sort_values("loss_ratio_pct", ascending=False)

    # ---------- 2. Loss ratio por policy year ----------
    lr_year = pol.groupby("policy_year")[["earned_premium", "incurred"]].sum()
    lr_year["loss_ratio_pct"] = 100 * lr_year["incurred"] / lr_year["earned_premium"]

    # ---------- 3. Frecuencia y severidad por causa ----------
    sev = claims.groupby("cause_of_loss").agg(claims=("claim_id", "count"),
                                              avg_severity=("incurred", "mean"),
                                              total_incurred=("incurred", "sum"))
    sev = sev.sort_values("total_incurred", ascending=False)

    # ---------- 4. Reporting lag (excluye fechas invalidas) ----------
    valid = claims[claims["report_lag_days"] >= 0]
    lag = valid.groupby("cause_of_loss")["report_lag_days"].agg(["mean", "median", "max"])

    total_lr = 100 * pol["incurred"].sum() / pol["earned_premium"].sum()
    print(f"Portfolio loss ratio (earned basis): {total_lr:.1f}%\n")
    print("Loss ratio by industry:\n", lr_ind.round(1), "\n")
    print("Loss ratio by policy year:\n", lr_year.round(1), "\n")
    print("Frequency / severity by cause:\n", sev.round(0), "\n")
    print("Reporting lag (days) by cause:\n", lag.round(1), "\n")

    # ---------- Graficos ----------
    fig, ax = plt.subplots(figsize=(8, 4.5))
    colors = ["#c0392b" if v > 100 else "#2c3e50" for v in lr_ind["loss_ratio_pct"]]
    ax.bar(lr_ind.index, lr_ind["loss_ratio_pct"], color=colors)
    ax.axhline(100, color="grey", linestyle="--", linewidth=1)
    ax.set_title("Loss ratio by industry (earned premium basis)")
    ax.set_ylabel("Loss ratio %")
    for i, v in enumerate(lr_ind["loss_ratio_pct"]):
        ax.text(i, v + 2, f"{v:.0f}%", ha="center")
    fig.tight_layout()
    fig.savefig(OUT / "loss_ratio_by_industry.png", dpi=120)

    fig, ax1 = plt.subplots(figsize=(8, 4.5))
    ax1.bar(sev.index, sev["claims"], color="#2c3e50")
    ax1.set_ylabel("Claim count (frequency)")
    ax2 = ax1.twinx()
    ax2.plot(sev.index, sev["avg_severity"], color="#e67e22", marker="o", linewidth=2)
    ax2.set_ylabel("Average severity ($)", color="#e67e22")
    ax2.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v/1000:,.0f}K"))
    ax1.set_title("Frequency vs. severity by cause of loss")
    fig.tight_layout()
    fig.savefig(OUT / "frequency_severity_by_cause.png", dpi=120)

    # ---------- Excel resumen ----------
    with pd.ExcelWriter(OUT / "portfolio_summary.xlsx") as xw:
        lr_ind.round(1).to_excel(xw, sheet_name="LR by industry")
        lr_year.round(1).to_excel(xw, sheet_name="LR by policy year")
        sev.round(0).to_excel(xw, sheet_name="Freq-Sev by cause")
        lag.round(1).to_excel(xw, sheet_name="Reporting lag")

    print(f"Graficos y Excel guardados en: {OUT}")


if __name__ == "__main__":
    main()
