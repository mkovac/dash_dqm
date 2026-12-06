#!/usr/bin/env python3
"""Scan every table in the ECAL schema: structure + rows.

  python scan_ecal_db.py                 # all tables, newest 20 rows each
  python scan_ecal_db.py run_info -n 0   # one table, all rows
  python scan_ecal_db.py -s              # all tables, structure only
  python scan_ecal_db.py --csv dump/     # also dump all rows to dump/<table>.csv
Password: ECAL_DB_PASSWORD or prompt.
"""
import argparse, csv, getpass, os, sys
from pathlib import Path
from sqlalchemy import MetaData, create_engine, func, inspect, select
from sqlalchemy.pool import NullPool

DSN = ("(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST=int2r-s.cern.ch)(PORT=10121))"
       "(CONNECT_DATA=(SERVICE_NAME=int2r_lb.cern.ch)(SERVER=DEDICATED)))")

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("tables", nargs="*", help="tables to scan (default: all tables in the schema)")
p.add_argument("-n", "--limit", type=int, default=20, help="rows per table, 0 = all")
p.add_argument("-w", "--width", type=int, default=40, help="max chars per cell")
p.add_argument("-s", "--structure-only", action="store_true")
p.add_argument("--csv", metavar="DIR", help="write all rows to DIR/<table>.csv")
p.add_argument("--schema", help="table owner, if not the login user")
p.add_argument("--user", default=os.environ.get("ECAL_DB_USER", "ecal_p2ug_conf_dev"))
p.add_argument("--dsn", default=os.environ.get("ECAL_DB_DSN", DSN))
p.add_argument("--thin", action="store_true", help="oracledb thin mode")
p.add_argument("--url", help="any SQLAlchemy URL instead, e.g. sqlite:///junk.db")
a = p.parse_args()

engine = (create_engine(a.url, poolclass=NullPool) if a.url else
          create_engine("oracle+oracledb://", thick_mode=not a.thin, poolclass=NullPool, connect_args={
              "user": a.user, "dsn": a.dsn,
              "password": os.environ.get("ECAL_DB_PASSWORD") or getpass.getpass(f"Password for {a.user}: ")}))


def fmt(v, w=None):
    s = ("NULL" if v is None else f"<{len(v)} bytes>" if isinstance(v, (bytes, bytearray))
         else str(v).replace("\n", "⏎").replace("\r", ""))
    return s if not w or len(s) <= w else s[:w - 1] + "…"


def grid(head, rows, w=None):
    rows = [[fmt(v, w) for v in r] for r in rows]
    ws = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(head)]
    for r in [head, ["-" * x for x in ws]] + rows:
        print("  " + "  ".join(c.ljust(x) for c, x in zip(r, ws)).rstrip())


insp = inspect(engine)
present = insp.get_table_names(schema=a.schema)
wanted = [t.lower() for t in (a.tables or present)]
tables = sorted(t for t in present if t.lower() in wanted)
missing = sorted(set(wanted) - {t.lower() for t in present})
if missing:
    sys.exit(f"not found: {', '.join(missing)}\npresent: {', '.join(sorted(present))}")
if not tables:
    sys.exit("no tables found (wrong --schema?)")

meta = MetaData(schema=a.schema)
meta.reflect(engine, only=tables)
with engine.connect() as conn:
    for t in tables:
        tbl = meta.tables[f"{a.schema}.{t}" if a.schema else t]
        n = conn.scalar(select(func.count()).select_from(tbl))
        pk = [c.name for c in tbl.primary_key]
        print(f"\n── {t}  ({n} rows) " + "─" * max(0, 70 - len(t)))
        grid(["column", "type", "null", "key"],
             [[c.name, str(c.type), "" if not c.nullable else "yes",
               " ".join(["PK"] * c.primary_key + [f"→{fk.column.table.name}.{fk.column.name}" for fk in c.foreign_keys])]
              for c in tbl.columns])
        order = [tbl.c[k].desc() for k in pk]
        if not a.structure_only and n:
            rows = conn.execute(select(tbl).order_by(*order).limit(a.limit or None)).all()
            print(f"  {'all' if len(rows) == n else f'newest {len(rows)} of'} {n} rows:")
            grid(list(tbl.columns.keys()), rows, a.width)
        if a.csv:
            path = Path(a.csv) / f"{t}.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(tbl.columns.keys())
                res = conn.execution_options(stream_results=True, yield_per=1000).execute(
                    select(tbl).order_by(*[tbl.c[k] for k in pk]))
                w.writerows([v.hex() if isinstance(v, (bytes, bytearray)) else v for v in r] for r in res)
            print(f"  → {path}")
