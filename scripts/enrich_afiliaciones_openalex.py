#!/usr/bin/env python3
"""Enriquece el grafo bibliografico IDEArq con afiliaciones institucionales.

Lee el grafo final (`idearq-graph-instances-dedup-v2.nt`), resuelve las autorias
de cada trabajo contra la API de OpenAlex y escribe una v3 que **solo anade**
triples, sin modificar ni eliminar ninguno de los existentes:

    <miembros> a org:Membership ;
        org:member       <persona> ;
        org:organization <organizacion> .

    <organizacion> a foaf:Organization ;
        foaf:name "Nombre de la institucion" .

La organizacion se identifica con su URI de ROR cuando OpenAlex la trae, de modo
que el nodo es enlazable fuera de IDEArq.

Uso:
    .venv-graph/bin/python scripts/enrich_afiliaciones_openalex.py
    .venv-graph/bin/python scripts/enrich_afiliaciones_openalex.py --limit 20 --dry-run

Las respuestas de OpenAlex se cachean en
`data/biblio-graph/_derived/openalex_authorships.json`: tras la primera pasada
completa el script funciona sin red.
"""
from __future__ import annotations

import argparse
import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

import pandas as pd
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import FOAF, OWL, RDF, RDFS

DC = Namespace("http://purl.org/dc/terms/")
BIBO = Namespace("http://purl.org/ontology/bibo/")
ORG = Namespace("https://www.w3.org/ns/org#")
IDQ = Namespace("http://idearq.org/resource/")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "biblio-graph"
CSV_FILE = DATA_DIR / "referencias_clean.csv"
GRAPH_IN = DATA_DIR / "idearq-graph-instances-dedup-v2.nt"
GRAPH_OUT = DATA_DIR / "idearq-graph-instances-dedup-v3.nt"
GRAPH_OUT_TTL = DATA_DIR / "idearq-graph-instances-dedup-v3.ttl"
CACHE_FILE = DATA_DIR / "_derived" / "openalex_authorships.json"

API = "https://api.openalex.org/works/{}?select=id,authorships"
USER_AGENT = "idearq-rag/1.0 (grafo bibliografico; contacto via idearq.org)"


# ─────────────────────────────────────────────────────────────────────────────
# Utilidades de nombres
# ─────────────────────────────────────────────────────────────────────────────
def _fold(text: str) -> str:
    """Minusculas, sin acentos y con toda la puntuacion convertida en espacio.

    El orden importa: se separa la puntuacion **antes** de descartar los
    caracteres no ASCII. Al reves, un guion tipografico (U+2010) se borra sin
    dejar separador y pega dos palabras: "Lalueza‐Fox" -> "laluezafox".
    """
    spaced = "".join(c if c.isalnum() else " " for c in str(text))
    folded = unicodedata.normalize("NFKD", spaced).encode("ascii", "ignore").decode()
    return " ".join(folded.lower().split())


def slug(name: str) -> str:
    """Misma normalizacion que normalizar-autores-v2, pero sin perder el
    separador cuando la puntuacion no es ASCII: tokens ordenados alfabeticamente."""
    return " ".join(sorted(_fold(name).split()))


# ─────────────────────────────────────────────────────────────────────────────
# OpenAlex con cache en disco
# ─────────────────────────────────────────────────────────────────────────────
def load_cache(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save_cache(path: Path, cache: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")


def fetch_authorships(openalex_ids: list[str], cache: dict, mailto: str, sleep: float) -> tuple[dict, int]:
    """Devuelve {openalex_id: [authorias]} y cuantas peticiones de red se hicieron."""
    requests_made, errors = 0, 0
    for oid in openalex_ids:
        if oid in cache:
            continue
        work_id = oid.rstrip("/").split("/")[-1]
        url = API.format(work_id)
        if mailto:
            url += f"&mailto={mailto}"
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.load(response)
            cache[oid] = payload.get("authorships", [])
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
            errors += 1
            print(f"  ! {oid}: {exc}")
            cache[oid] = None  # se reintenta en la proxima ejecucion
        requests_made += 1
        if sleep:
            time.sleep(sleep)
    return cache, requests_made


# ─────────────────────────────────────────────────────────────────────────────
# Indices del grafo
# ─────────────────────────────────────────────────────────────────────────────
def article_by_identifier(graph: Graph) -> dict[str, URIRef]:
    """Mapa id -> URI del documento, usando dc:identifier (unico salvo 1 caso)."""
    index, duplicated = {}, set()
    for subject, ident in graph.subject_objects(DC.identifier):
        key = str(ident).strip()
        if key in index and index[key] != subject:
            duplicated.add(key)
        index.setdefault(key, subject)
    for key in duplicated:
        index.pop(key, None)
    return index


def creators_by_article(graph: Graph) -> dict[URIRef, dict[str, URIRef]]:
    """{documento: {slug del nombre: persona}} a partir de dc:creator + foaf:name."""
    names = {p: str(n) for p, n in graph.subject_objects(FOAF.name)}
    result: dict[URIRef, dict[str, URIRef]] = defaultdict(dict)
    for article, person in graph.subject_objects(DC.creator):
        name = names.get(person)
        if name:
            result[article].setdefault(slug(name), person)
    return result


def tokens_and_initials(name: str) -> tuple[set[str], set[str]]:
    """Tokens significativos (>=3 letras) e iniciales, en cualquier orden.

    El grafo guarda nombres como "Pérez Jordà, Guillem" o "B P PETTITT", y
    OpenAlex devuelve "Guillem Pérez Jordà" o "Paul Pettitt". Comparar el nombre
    completo falla; comparar conjuntos de tokens e iniciales no.
    """
    tokens = _fold(name).split()
    significant = {t for t in tokens if len(t) >= 3}
    initials = {t[0] for t in tokens}
    return significant, initials


def match_person(author_name: str, candidates: dict[str, URIRef]) -> tuple[URIRef | None, str]:
    """Empareja un autor de OpenAlex con una persona del grafo.

    Solo se compara contra los `dc:creator` de ese mismo articulo, que es un
    conjunto pequeno. Criterio: los tokens significativos del nombre mas corto
    deben estar contenidos en los del mas largo, y las iniciales deben encajar
    en una de las dos direcciones. Si hay mas de un candidato, se descarta.
    """
    target_sig, target_ini = tokens_and_initials(author_name)
    if not target_sig or not candidates:
        return None, "sin-candidatos"

    exact = candidates.get(slug(author_name))
    if exact is not None:
        return exact, "exacto"

    matches = []
    for candidate_slug, uri in candidates.items():
        sig, ini = tokens_and_initials(candidate_slug)
        if not sig:
            continue
        short, long = (sig, target_sig) if len(sig) <= len(target_sig) else (target_sig, sig)
        initials_ok = ini <= target_ini or target_ini <= ini
        if short <= long and initials_ok:
            matches.append((len(sig & target_sig), uri))

    if len(matches) == 1:
        return matches[0][1], "tokens"
    if len(matches) > 1:
        matches.sort(key=lambda pair: -pair[0])
        return None, "ambiguo"
    return None, "sin-match"


def organization_uri(institution: dict, used: dict[str, str]) -> tuple[URIRef, bool]:
    """URI de ROR si existe; si no, una URI local estable."""
    ror = (institution.get("ror") or "").strip()
    if ror:
        return URIRef(ror), True
    name = institution.get("display_name") or "sin-nombre"
    local_slug = re.sub(r"[^a-z0-9]+", "_", slug(name)).strip("_") or "sin_nombre"
    used[local_slug] = name
    return IDQ[f"organization/{local_slug}"], False


# ─────────────────────────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--graph-in", type=Path, default=GRAPH_IN)
    parser.add_argument("--graph-out", type=Path, default=GRAPH_OUT)
    parser.add_argument("--cache", type=Path, default=CACHE_FILE)
    parser.add_argument("--mailto", default="", help="email para el pool polite de OpenAlex")
    parser.add_argument("--limit", type=int, default=0, help="procesar solo N trabajos (pruebas)")
    parser.add_argument("--sleep", type=float, default=0.12, help="pausa entre peticiones")
    parser.add_argument("--dry-run", action="store_true", help="no escribe el grafo")
    args = parser.parse_args()

    print(f"Grafo de entrada: {args.graph_in.name}")
    graph = Graph()
    graph.parse(str(args.graph_in), format="nt")
    base_triples = len(graph)
    print(f"  {base_triples:,} triples")

    frame = pd.read_csv(CSV_FILE, dtype=str).fillna("")
    with_openalex = frame[frame["openalex_id"] != ""]
    # Cuatro filas repiten openalex_id: sin deduplicar se cuentan dos veces sus autorias.
    openalex_ids = list(dict.fromkeys(str(o).strip() for o in with_openalex["openalex_id"]))
    if args.limit:
        openalex_ids = openalex_ids[: args.limit]
    print(f"Trabajos con openalex_id: {len(openalex_ids)}")

    cache = load_cache(args.cache)
    cache, requests_made = fetch_authorships(openalex_ids, cache, args.mailto, args.sleep)
    save_cache(args.cache, {k: v for k, v in cache.items() if v is not None})
    print(f"  peticiones de red: {requests_made} (cache: {len(cache)})")

    by_id = article_by_identifier(graph)
    creators = creators_by_article(graph)

    stats = defaultdict(int)
    organizations: dict[URIRef, str] = {}
    local_orgs: dict[str, str] = {}
    memberships: set[tuple[URIRef, URIRef]] = set()

    for oid in openalex_ids:
        authorships = cache.get(oid) or []
        if not authorships:
            stats["trabajos_sin_datos"] += 1
            continue

        doc_key = str(with_openalex.loc[with_openalex["openalex_id"] == oid, "id"].iloc[0]).strip()
        article = by_id.get(doc_key)
        if article is None:
            stats["trabajos_fuera_del_grafo"] += 1
            continue
        stats["trabajos_resueltos"] += 1

        candidates = creators.get(article, {})
        for authorship in authorships:
            person_name = (authorship.get("author") or {}).get("display_name") or ""
            person, how = match_person(person_name, candidates)
            stats[f"autorias_{how}"] += 1
            if person is None:
                continue
            for institution in authorship.get("institutions") or []:
                org_uri, has_ror = organization_uri(institution, local_orgs)
                organizations[org_uri] = institution.get("display_name") or str(org_uri)
                stats["org_con_ror" if has_ror else "org_sin_ror"] += 1
                memberships.add((person, org_uri))

    print("\nEmparejamiento de autorias")
    for key in ("autorias_exacto", "autorias_tokens", "autorias_ambiguo",
                "autorias_sin-match", "autorias_sin-candidatos"):
        print(f"  {key:28s} {stats[key]:>6d}")
    print(f"\nTrabajos resueltos: {stats['trabajos_resueltos']}"
          f" | sin datos: {stats['trabajos_sin_datos']}"
          f" | fuera del grafo: {stats['trabajos_fuera_del_grafo']}")
    print(f"Organizaciones distintas: {len(organizations)}"
          f" (con ROR: {stats['org_con_ror']}, locales: {stats['org_sin_ror']})")
    print(f"Membresias persona-organizacion: {len(memberships)}")

    if args.dry_run:
        print("\n--dry-run: no se escribe nada")
        return

    for org_uri, name in sorted(organizations.items()):
        graph.add((org_uri, RDF.type, FOAF.Organization))
        graph.add((org_uri, FOAF.name, Literal(name)))

    for person, org_uri in sorted(memberships):
        person_slug = str(person).rsplit("/", 1)[-1]
        org_slug = str(org_uri).rstrip("/").rsplit("/", 1)[-1]
        node = IDQ[f"membership/{person_slug}__{org_slug}"]
        graph.add((node, RDF.type, ORG.Membership))
        graph.add((node, ORG.member, person))
        graph.add((node, ORG.organization, org_uri))

    added = len(graph) - base_triples
    print(f"\nTriples anadidos: {added:,}  ->  total {len(graph):,}")

    ttl_out = args.graph_out.with_suffix(".ttl")
    lines = sorted(graph.serialize(format="nt").splitlines())
    args.graph_out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    for prefix, namespace in (("org", ORG), ("foaf", FOAF), ("dc", DC), ("bibo", BIBO)):
        graph.bind(prefix, namespace)
    graph.serialize(destination=str(ttl_out), format="turtle")

    for path in (args.graph_out, ttl_out):
        try:
            shown = path.resolve().relative_to(PROJECT_ROOT.resolve())
        except ValueError:
            shown = path
        print(f"  ✓ {shown}")


if __name__ == "__main__":
    main()
