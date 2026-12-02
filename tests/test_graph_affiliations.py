"""Regression tests for the v3 affiliation enrichment (OpenAlex -> org:Membership).

    .venv-graph/bin/python tests/test_graph_affiliations.py

No network: reads committed artefacts and the local cache only.
Covers graph/ontology shape, the name matcher and the `--graph-out` contract.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from rdflib import Graph, Namespace
from rdflib.namespace import FOAF, OWL, RDF, RDFS

_REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(_REPO_ROOT), str(_REPO_ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import enrich_afiliaciones_openalex as enrich  # noqa: E402

ORG = Namespace("https://www.w3.org/ns/org#")
DATA = _REPO_ROOT / "data" / "biblio-graph"
NT_V2 = DATA / "idearq-graph-instances-dedup-v2.nt"
NT_V3 = DATA / "idearq-graph-instances-dedup-v3.nt"
TTL_V6 = DATA / "idearq-biblio-v6.ttl"
CACHE = DATA / "_derived" / "openalex_authorships.json"
ADDED = {str(ORG.member), str(ORG.organization)}


def _load(path: Path) -> Graph:
    graph = Graph()
    graph.parse(str(path), format="nt")
    return graph


def test_v3_contains_every_v2_triple():
    v2, v3 = _load(NT_V2), _load(NT_V3)
    assert [t for t in v2 if t not in v3] == []


def test_v3_only_adds_membership_predicates():
    v2, v3 = _load(NT_V2), _load(NT_V3)
    added = {str(p) for p in set(v3.predicates()) - set(v2.predicates())}
    assert added <= ADDED, f"unexpected new predicates: {added - ADDED}"


def test_every_membership_has_one_member_and_one_org():
    v3 = _load(NT_V3)
    for membership in v3.subjects(RDF.type, ORG.Membership):
        assert len(list(v3.objects(membership, ORG.member))) == 1, membership
        assert len(list(v3.objects(membership, ORG.organization))) == 1, membership


def test_membership_endpoints_are_typed():
    v3 = _load(NT_V3)
    for membership in v3.subjects(RDF.type, ORG.Membership):
        assert (v3.value(membership, ORG.member), RDF.type, FOAF.Person) in v3
        assert (v3.value(membership, ORG.organization), RDF.type, FOAF.Organization) in v3


def test_no_role_instances_invented():
    """No hay fuente de roles: el grafo no debe inventarlos."""
    v3 = _load(NT_V3)
    assert list(v3.subjects(RDF.type, ORG.Role)) == []
    assert list(v3.triples((None, ORG.role, None))) == []


def test_org_namespace_is_https():
    v3 = _load(NT_V3)
    assert [t for t in v3 if any("http://www.w3.org/ns/org#" in str(x) for x in t)] == []
    assert list(v3.subjects(RDF.type, ORG.Membership))


def test_ontology_declares_org_organization():
    onto = Graph()
    onto.parse(str(TTL_V6), format="turtle")
    assert (ORG.organization, RDF.type, OWL.ObjectProperty) in onto
    assert (ORG.organization, RDFS.domain, ORG.Membership) in onto
    assert (ORG.organization, RDFS.range, FOAF.Organization) in onto


def test_slug_keeps_unicode_punctuation_as_separator():
    assert enrich.slug("Carles Lalueza\u2010Fox") == "carles fox lalueza"
    assert enrich.slug("L\u00f3pez-Costas, Olalla") == "costas lopez olalla"


def test_match_person_handles_unicode_hyphen():
    v2 = _load(NT_V2)
    person = next(
        (p for p in v2.subjects(RDF.type, FOAF.Person)
         if "lalueza" in str(v2.value(p, FOAF.name) or "").lower()),
        None,
    )
    assert person is not None
    candidates = {enrich.slug(str(v2.value(person, FOAF.name))): person}
    assert enrich.match_person("Carles Lalueza\u2010Fox", candidates)[0] == person


def test_graph_out_option_controls_both_outputs():
    tmp = Path(tempfile.mkdtemp())
    saved = (enrich.CACHE_FILE, enrich.PROJECT_ROOT)
    try:
        enrich.CACHE_FILE = tmp / "cache.json"
        enrich.PROJECT_ROOT = tmp
        shutil.copy(CACHE, enrich.CACHE_FILE)

        requested, argv = tmp / "requested.nt", sys.argv
        sys.argv = ["enrich", "--graph-out", str(requested), "--limit", "1"]
        try:
            enrich.main()
        finally:
            sys.argv = argv

        assert requested.exists()
        assert requested.with_suffix(".ttl").exists(), "--graph-out ignored for the .ttl output"
        assert not (tmp / "default.ttl").exists()
    finally:
        enrich.CACHE_FILE, enrich.PROJECT_ROOT = saved
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    failures = 0
    for name, function in sorted(globals().items()):
        if name.startswith("test_") and callable(function):
            try:
                function()
                print("PASS", name)
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print("FAIL", name, ":", exc)
    sys.exit(1 if failures else 0)
