"""Step 4 - run every query in sql/queries.sql and save the results as Markdown.

Output: reports/sql_results.md
"""
import re
import sqlite3

import pandas as pd

from config import DB_PATH, ROOT, SQL_DIR


def load_queries(path):
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^-- name:\s*(\S+)\s*$", text, flags=re.M)
    out = []
    for name, body in zip(parts[1::2], parts[2::2]):
        q = re.search(r"^-- Q:\s*(.+)$", body, flags=re.M)
        out.append((name, q.group(1) if q else "", body.strip()))
    return out


def main():
    con = sqlite3.connect(DB_PATH)
    lines = ["# SQL query results\n", f"Database: `{DB_PATH.relative_to(ROOT)}`; queries: `sql/queries.sql`.\n"]
    for name, question, sql in load_queries(SQL_DIR / "queries.sql"):
        df = pd.read_sql_query(sql, con)
        print(f"{name}: {len(df)} rows")
        lines += [f"\n## {name}\n", f"**{question}**\n", "```sql", sql, "```\n", df.to_markdown(index=False), ""]
    con.close()
    (ROOT / "reports" / "sql_results.md").write_text("\n".join(lines), encoding="utf-8")
    print("saved reports/sql_results.md")


if __name__ == "__main__":
    main()
