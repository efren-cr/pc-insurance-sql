r"""
run_sql.py
Corre las queries de sql/queries.sql contra data/insurance.db y muestra los resultados.
Uso:
  python python\run_sql.py        -> corre todas
  python python\run_sql.py 3      -> corre solo la Q3
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "insurance.db"
QUERIES = ROOT / "sql" / "queries.sql"


def load_queries():
    """Separa el archivo en bloques que empiezan con '-- Q<n>.'"""
    blocks, current = [], None
    for line in QUERIES.read_text(encoding="utf-8").splitlines():
        if line.startswith("-- Q") and "." in line[:8]:
            current = {"title": line[3:].strip(), "question": "", "sql": []}
            blocks.append(current)
        elif current is not None:
            if line.startswith("-- Business question:"):
                current["question"] = line.replace("-- Business question:", "").strip()
            else:
                current["sql"].append(line)
    return blocks


def print_table(headers, rows):
    rows = [["" if v is None else (f"{v:,.0f}" if isinstance(v, float) and (abs(v) >= 1000 or v.is_integer())
             else str(v)) for v in r] for r in rows]
    widths = [max(len(str(h)), *(len(r[i]) for r in rows)) if rows else len(str(h))
              for i, h in enumerate(headers)]
    line = "  ".join(str(h).ljust(w) for h, w in zip(headers, widths))
    print(line)
    print("-" * len(line))
    for r in rows:
        print("  ".join(v.rjust(w) if v.replace(",", "").replace(".", "").replace("-", "").isdigit()
                        else v.ljust(w) for v, w in zip(r, widths)))


def main():
    con = sqlite3.connect(DB)
    blocks = load_queries()
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for b in blocks:
        num = b["title"].split(".")[0].lstrip("Q")
        if only and num != only:
            continue
        print(f"\n=== {b['title']} ===")
        print(f"Q: {b['question']}\n")
        cur = con.execute("\n".join(b["sql"]))
        print_table([d[0] for d in cur.description], cur.fetchall())
    con.close()


if __name__ == "__main__":
    main()
