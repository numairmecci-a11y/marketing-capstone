"""Save a summary of each analysis to SQLite so results can be compared over time."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

DEFAULT_DB = Path("data/history.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at TEXT NOT NULL,
    source TEXT NOT NULL,
    spend REAL, revenue REAL, roas REAL, cpa REAL, ctr REAL,
    campaigns INTEGER,
    statuses TEXT  -- JSON, e.g. {"Scale": 4, "Pause": 3}
)
"""


def _connect(db_path: str | Path) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    try:
        con.execute(SCHEMA)
    except Exception:
        con.close()
        raise
    return con


def save_run(result: dict, source: str, db_path: str | Path = DEFAULT_DB) -> int:
    t = result["totals"]
    counts: dict[str, int] = {}
    for f in result["findings"]:
        counts[f.status] = counts.get(f.status, 0) + 1
    with closing(_connect(db_path)) as con, con:
        cur = con.execute(
            "INSERT INTO runs (run_at, source, spend, revenue, roas, cpa, ctr, campaigns, statuses) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), source, t.get("spend"), t.get("revenue"),
             t.get("roas"), t.get("cpa"), t.get("ctr"), len(result["findings"]), json.dumps(counts)),
        )
        run_id = int(cur.lastrowid)
        cur.close()
        return run_id


def load_runs(db_path: str | Path = DEFAULT_DB) -> list[dict]:
    if not Path(db_path).exists():
        return []
    with closing(_connect(db_path)) as con, con:
        con.row_factory = sqlite3.Row
        with closing(con.execute("SELECT * FROM runs ORDER BY id DESC")) as cursor:
            rows = cursor.fetchall()
    return [dict(r) | {"statuses": json.loads(r["statuses"] or "{}")} for r in rows]
