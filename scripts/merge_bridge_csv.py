#!/usr/bin/env python3
"""Merge bridge shard CSVs and emit combo-level summary.

Usage:
  python scripts/merge_bridge_csv.py data/results/bridge_3emb_full_shard*.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List

METRICS = [
    "hit_at_k",
    "reciprocal_rank",
    "hit_at_5",
    "mrr_at_5",
    "faithfulness",
    "context_precision",
    "context_recall",
    "answer_correctness",
    "latency_retrieval_s",
    "latency_gen_s",
    "latency_judge_s",
]


def _num(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()

    rows: List[Dict[str, str]] = []
    fieldnames: List[str] = []
    for path in args.inputs:
        with path.open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for name in reader.fieldnames or []:
                if name not in fieldnames:
                    fieldnames.append(name)
            for row in reader:
                rows.append(row)

    if not rows:
        raise SystemExit("no rows found")

    # A resumed shard can contain the same (combo, question) more than once.
    deduped: Dict[tuple, Dict[str, str]] = {}
    for row in rows:
        key = (row.get("combo", ""), row.get("question_id") or row.get("question", ""))
        deduped[key] = row
    merged = list(deduped.values())

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = args.out or Path("data/results/bridge_3emb_full_merged_%s.csv" % stamp)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=fieldnames, extrasaction="ignore", restval=""
        )
        writer.writeheader()
        writer.writerows(merged)

    by_combo: Dict[str, List[Dict[str, str]]] = {}
    for row in merged:
        by_combo.setdefault(row.get("combo", ""), []).append(row)

    summary: List[Dict[str, Any]] = []
    for combo, group in sorted(by_combo.items()):
        item: Dict[str, Any] = {
            "combo": combo,
            "rows": len(group),
            "errors": sum(1 for r in group if r.get("error")),
        }
        first = group[0]
        for key in ("embedding", "llm", "prompt", "temperature", "use_rerank"):
            item[key] = first.get(key)
        for metric in METRICS:
            vals = [_num(r.get(metric)) for r in group]
            vals = [v for v in vals if v is not None]
            item[metric] = round(mean(vals), 6) if vals else None
        summary.append(item)

    summary_path = args.summary or Path(
        "data/results/bridge_3emb_summary_%s.csv" % stamp
    )
    with summary_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary[0].keys()))
        writer.writeheader()
        writer.writerows(summary)

    print(
        json.dumps(
            {
                "rows_in": len(rows),
                "rows_merged": len(merged),
                "combos": len(by_combo),
                "out": str(out),
                "summary": str(summary_path),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
