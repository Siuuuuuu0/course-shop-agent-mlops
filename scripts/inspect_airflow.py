from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        runs = [dict(row) for row in conn.execute(
            "SELECT run_id, state, execution_date FROM dag_run WHERE dag_id = ? ORDER BY execution_date",
            ("course_shop_lifecycle",),
        )]
        for run in runs:
            run["tasks"] = {row["task_id"]: row["state"] for row in conn.execute(
                "SELECT task_id, state FROM task_instance WHERE dag_id = ? AND run_id = ? ORDER BY task_id",
                ("course_shop_lifecycle", run["run_id"]),
            )}
    finally:
        conn.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"dag_id": "course_shop_lifecycle", "runs": runs}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"run_states": [run["state"] for run in runs], "run_count": len(runs)}))


if __name__ == "__main__":
    main()
