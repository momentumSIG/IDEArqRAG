"""Replay the region resolver over the 32 eval questions (Parche A, evidence).

Reads the gold labels, injects an AUDITED vocabulary subset (the full vocabulary
lives in Weaviate; the values below are the audited ones, same subset as the tests
plus "Illes Balears", the region of the Q7 gold, verified during the 2026-10 audit),
and compares the round-1 behaviour with the new resolver:

    OLD: matched_region = next((r for r in regions if _fold(r) in q), None)
    NEW: resolve_region(question, regions) + the unresolved-area policy

Expected diffs, exactly these (and nothing else):
    Q7   region None -> "Illes Balears"          (alias fix, filter now fires)
    Q8   same route; region None; note "sureste" (fires, context carries the note)
    Q14  filter:superlative_date -> topk         (no scope left -> similarity path)

Any other diff is a regression: the script exits 1.
"""
from __future__ import annotations

import csv
import importlib.util
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import src.geo_route as geo_route  # noqa: E402

# Audited subset (see tests/test_geo_route.py and the 2026-10 region audit).
PERIODS = [
    "calcolítico",
    "calcolítico, edad del bronce",
    "edad del bronce",
    "edad del hierro",
    "epipaleolítico / mesolítico",
    "neolítico",
    "neolítico, calcolítico",
    "paleolítico",
    "paleolítico, neolítico",
    "romano",
]
REGIONS = ["A Coruña", "Almería", "Barcelona", "Córdoba", "Granada", "Jaén",
           "Madrid", "Sevilla", "Illes Balears"]

CSV_PATH = os.path.join(_REPO_ROOT, "data", "results",
                        "eval_ablation_retrieval_full_20261009_112109.csv")
EXPECTED_REGION_DIFFS = {7: ("None", "Illes Balears")}
EXPECTED_ROUTE_DIFFS = {14: ("filter:superlative_date", "topk")}
EXPECTED_NOTES = {8: "sureste"}


def _load_gold_labels():
    path = os.path.join(_REPO_ROOT, "data", "eval_gold_labels.py")
    spec = importlib.util.spec_from_file_location("eval_gold_labels", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.GOLD_LABELS


def _old_resolve(question: str, regions):
    q = geo_route._fold(question)
    return next((r for r in regions if r and geo_route._fold(r) in q), None)


def _route_kind(plan) -> str:
    return "topk" if plan is None else "filter:" + plan["kind"]


def main() -> int:
    gold = _load_gold_labels()

    csv_routes = {}
    with open(CSV_PATH, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            csv_routes.setdefault(row["question"].strip(), set()).add(row["route"])

    def _stub(collection, prop, limit=geo_route.VOCAB_LIMIT, warnings=None):
        return {"periodo": PERIODS, "region": REGIONS}.get(prop, [])

    original = geo_route._collection_values
    geo_route._collection_values = _stub
    try:
        region_diffs, route_diffs, note_diffs, unexpected = {}, {}, {}, []
        for key in sorted(gold):
            question = (gold[key].get("question") or "").strip()
            if not question:
                continue
            plan = geo_route.plan_geo_query(question, "IdearqGTE_800_50_v2")
            routes = csv_routes.get(question) or set()
            old_filters = sorted(r for r in routes if r.startswith("filter:"))
            new_kind = _route_kind(plan)
            new_region = plan.get("region") if plan else None
            old_region = _old_resolve(question, REGIONS)
            # A region change is behavioural only when the route fires now and fired
            # before (the WHERE clause reads plan["region"] only for filter routes).
            if plan is not None and old_filters and old_region != new_region:
                region_diffs[key] = (str(old_region), str(new_region))
            if old_filters:
                if len(old_filters) == 1 and old_filters[0] != new_kind:
                    route_diffs[key] = (old_filters[0], new_kind)
            elif plan is not None:
                route_diffs[key] = ("topk", new_kind)
            note = plan.get("unresolved_area") if plan else None
            if note:
                note_diffs[key] = note
        for diffs, expected, what in (
                (region_diffs, EXPECTED_REGION_DIFFS, "region"),
                (route_diffs, EXPECTED_ROUTE_DIFFS, "route"),
                (note_diffs, EXPECTED_NOTES, "note")):
            for key, value in diffs.items():
                if expected.get(key) != (tuple(value) if isinstance(value, tuple) else value):
                    unexpected.append(f"{what} Q{key}: {value!r} (not expected)")
            for key in expected:
                if key not in diffs:
                    unexpected.append(f"{what} Q{key}: expected diff did not happen")
    finally:
        geo_route._collection_values = original

    print("Parche A - region resolver replay (32 questions, audited subset)")
    print("region diffs :", region_diffs or "none")
    print("route diffs  :", route_diffs or "none")
    print("area notes   :", note_diffs or "none")
    if unexpected:
        print("UNEXPECTED DIFFS:")
        for line in unexpected:
            print("  -", line)
        return 1
    print("OK: exactly the three expected behaviour changes, no regressions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
