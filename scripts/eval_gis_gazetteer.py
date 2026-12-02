"""Compare Route B's geo questions with the city table vs the GeoNames gazetteer.

This is the Option 1 evaluation. It runs Q1 (Jaén), Q33 (30 km radius) and Q34
(Ca Na Costa radius) twice: with `GEO_USE_GAZETTEER=0` (CITY_COORDS/CSV) and
with `GEO_USE_GAZETTEER=1` (IGN gazetteer). The gold labels come from
`data/eval_gold_labels.py`.

Usage (from the repository root):

    env_rag/bin/python scripts/eval_gis_gazetteer.py
    env_rag/bin/python scripts/eval_gis_gazetteer.py --weaviate-url http://c202-16:8080

The script only reads; it never writes Weaviate and never rebuilds the cache.
"""
from __future__ import annotations

import argparse
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

SERVICES_ENV = "/mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/services-weaviate.env"


def _env_value(path: str, key: str) -> str:
    try:
        for raw in open(path):
            line = raw.strip()
            if line.startswith("export "):
                line = line[len("export "):]
            if "=" in line:
                name, _, value = line.partition("=")
                if name.strip() == key:
                    return value.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def _names(result):
    return [d.metadata.get("yacimiento_nombre") for d in result.structured_docs]


def _distances(result):
    return [d.metadata.get("_distance_km") for d in result.structured_docs]


def _norm(name) -> str:
    return " ".join((name or "").split())


def _compare(label: str, got, expected, mode: str) -> bool:
    got = [_norm(n) for n in got]
    expected = [_norm(n) for n in expected]
    if mode == "top1":
        ok = bool(got) and bool(expected) and got[0] == expected[0]
        print("  %s: %s (top1=%r, gold=%r)"
              % (label, "MATCH" if ok else "MISMATCH",
                 got[0] if got else None, expected[0] if expected else None))
        return ok
    got_set, expected_set = set(got), set(expected)
    missing = sorted(expected_set - got_set)
    extra = sorted(got_set - expected_set)
    ok = got_set == expected_set
    print("  %s: %s" % (label, "MATCH" if ok else "MISMATCH"))
    if missing:
        print("    missing: %s" % ", ".join(missing))
    if extra:
        print("    extra:   %s" % ", ".join(extra))
    return ok


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weaviate-url", default=None)
    parser.add_argument("--collection", default="IdearqGTE_800_50_v2")
    parser.add_argument("--top-n", type=int, default=10)
    args = parser.parse_args(argv)

    url = args.weaviate_url or _env_value(SERVICES_ENV, "WEAVIATE_URL") or "http://c202-16:8080"
    os.environ["GEO_WEAVIATE_URL"] = url
    os.environ["GEO_CITY_COORDS_FILE"] = os.path.join(
        _REPO_ROOT, "data", "geo", "capitales_provincias.csv")
    os.environ.pop("GEO_USE_CITY_COORDS", None)

    import src.geo_route as geo
    from data.eval_gold_labels import gold_docs
    from data.eval_questions import get_eval_items

    items = get_eval_items()
    questions = {
        "Q1": (items[1]["input"]["question"], 2, "top1"),
        "Q33": (items[32]["input"]["question"], 33, "set"),
        "Q34": (items[33]["input"]["question"], 34, "set"),
    }
    gold = {name: [d.get("yacimiento_nombre") for d in gold_docs(key)]
            for name, (_, key, _mode) in questions.items()}

    print("Weaviate: %s | collection: %s" % (url, args.collection))
    print("geo_route URL: %s" % geo.GEO_WEAVIATE_URL)
    print("CSV: %s" % os.environ["GEO_CITY_COORDS_FILE"])

    overall = {}
    for mode, flag in (("csv", "0"), ("gazetteer", "1")):
        os.environ["GEO_USE_GAZETTEER"] = flag
        geo._GAZETTEER_CITIES_CACHE = None
        geo._PROPERTY_CACHE.clear()
        print("\n" + "=" * 78)
        print("MODE: %s (GEO_USE_GAZETTEER=%s)" % (mode, flag))
        print("=" * 78)
        overall[mode] = {}
        for name, (question, _key, compare_mode) in questions.items():
            print("\n--- %s: %s" % (name, question))
            result = geo.retrieve_filtered(question, collection=args.collection,
                                           top_n=args.top_n)
            if result is None:
                print("  plan: None (route did not fire)")
                overall[mode][name] = False
                continue
            print("  plan: %s | region=%r | radius_km=%r | city=%r"
                  % (result.plan.get("kind"), result.plan.get("region"),
                     result.plan.get("radius_km"), result.plan.get("city")))
            print("  n_candidates=%d n_sites=%d structured=%d pdf=%d"
                  % (result.n_candidates, result.n_sites,
                     len(result.structured_docs), result.n_pdf_docs))
            names = _names(result)
            distances = _distances(result)
            for i, (site, dist) in enumerate(zip(names, distances), 1):
                print("    %2d. %-38s %s km" % (i, site, dist))
            if result.warnings:
                for warning in result.warnings:
                    print("  warn: %s" % warning.strip())
            if result.errors:
                for error in result.errors:
                    print("  err: %s" % error.strip())
            overall[mode][name] = _compare(name, names, gold[name], compare_mode)

    print("\n" + "=" * 78)
    print("SUMMARY")
    print("=" * 78)
    for mode in ("csv", "gazetteer"):
        passed = sum(1 for ok in overall[mode].values() if ok)
        print("%-10s %d/%d questions match the gold set" % (mode, passed, len(overall[mode])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
