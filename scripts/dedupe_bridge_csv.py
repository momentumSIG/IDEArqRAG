#!/usr/bin/env python3
"""Deduplicate bridge CSVs by (combo, question_id), preferring non-error rows.

Usage:
  python scripts/dedupe_bridge_csv.py data/results/bridge_3emb_full_e5-qwen_*.csv
  python scripts/dedupe_bridge_csv.py --out ... input.csv
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path
from typing import Dict, List


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    rows: List[Dict[str, str]] = list(csv.DictReader(args.input.open(encoding="utf-8", newline="")))
    if not rows:
        raise SystemExit("empty input")
    fieldnames = list(rows[0].keys())

    # Later rows win only if they are non-error, or if no non-error row exists.
    chosen: Dict[tuple, Dict[str, str]] = {}
    for row in rows:
        key = (row.get("combo", ""), row.get("question_id") or row.get("question", ""))
        previous = chosen.get(key)
        is_error = bool(row.get("error"))
        if previous is None or not is_error or previous.get("error"):
            chosen[key] = row

    out = args.out or args.input.with_name(args.input.stem + "_deduped.csv")
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(chosen.values())

    errors = sum(1 for r in chosen.values() if r.get("error"))
    print(
        "in=%d out=%d duplicates_removed=%d errors_remaining=%d out=%s"
        % (len(rows), len(chosen), len(rows) - len(chosen), errors, out)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
