#!/usr/bin/env python3
"""Genera las figuras del grafo bibliografico IDEArq para la presentacion.

Salidas en img/grafo/:
  esquema-ontologia.{dot,svg,png}   Modelo conceptual (clases + propiedades)
  ego-network-<slug>.{dot,svg,png}  Subgrafo real de un autor (datos del .nt)

Uso:
    .venv-graph/bin/python notebooks/graph/figuras_grafo.py
    .venv-graph/bin/python notebooks/graph/figuras_grafo.py --author "João Luís Cardoso"

Requiere el binario `dot`/`sfdp` (Graphviz) y `rsvg-convert` en el PATH.
"""
from __future__ import annotations

import argparse
import subprocess
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx
from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import FOAF, RDF

DC = Namespace("http://purl.org/dc/terms/")
BIBO = Namespace("http://purl.org/ontology/bibo/")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
IDQ = Namespace("http://idearq.org/resource/")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
NT_FILE = PROJECT_ROOT / "data" / "biblio-graph" / "idearq-graph-instances-dedup-v3.nt"
OUT_DIR = PROJECT_ROOT / "img" / "grafo"

FONT = "Arial"

# Paleta (fondo blanco, apta para proyector)
C_PERSON = "#1F3A5F"
C_COAUTHOR = "#4A90D9"
C_ARTICLE = "#2E9E5B"
C_JOURNAL = "#D98324"
C_TOPIC = "#7B5EA7"
C_ORG = "#A63446"
C_MUTED = "#94A3B8"
C_TEXT = "#1F2937"


# ─────────────────────────────────────────────────────────────────────────────
# Utilidades
# ─────────────────────────────────────────────────────────────────────────────
def esc(text: str) -> str:
    """Escapa texto para etiquetas DOT entre comillas."""
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def trunc(text: str, width: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def slug(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c.lower() if c.isalnum() else "-" for c in norm).strip("-").replace("--", "-")


def html_label(title: str, sub: str = "", size: int = 13, color: str = C_TEXT,
               sub_color: str = "#64748B", sub_size: int = 9) -> str:
    """Etiqueta HTML de dos lineas: titulo en negrita + termino RDF en gris."""
    parts = [f'<B><FONT POINT-SIZE="{size}" COLOR="{color}">{esc(title)}</FONT></B>']
    if sub:
        parts.append(
            f'<BR/><FONT POINT-SIZE="{sub_size}" COLOR="{sub_color}">{esc(sub)}</FONT>'
        )
    return "<" + "".join(parts) + ">"


def render(dot_source: str, stem: Path, engine: str = "dot", png_width: int = 3200) -> None:
    dot_file = stem.with_suffix(".dot")
    svg_file = stem.with_suffix(".svg")
    png_file = stem.with_suffix(".png")
    dot_file.write_text(dot_source, encoding="utf-8")
    cmd = engine.split() + ["-Tsvg", str(dot_file), "-o", str(svg_file)]
    subprocess.run(cmd, check=True)
    subprocess.run(
        ["rsvg-convert", "-w", str(png_width), str(svg_file), "-o", str(png_file)],
        check=True,
    )
    for f in (dot_file, svg_file, png_file):
        print(f"  ✓ {f.relative_to(PROJECT_ROOT)}")


# ─────────────────────────────────────────────────────────────────────────────
# Figura 1 — Esquema ontologico
# ─────────────────────────────────────────────────────────────────────────────
def graph_stats(path: Path) -> dict[str, int]:
    """Recuentos reales del grafo, para que la figura no lleve numeros a mano."""
    from rdflib.namespace import RDF

    graph = Graph()
    graph.parse(str(path), format="nt")
    BIBO_NS = "http://purl.org/ontology/bibo/"

    def count_type(type_uri) -> int:
        return len(set(graph.subjects(RDF.type, type_uri)))

    # Documentos, no revistas: bibo:Journal es un contenedor, no una publicacion.
    journals = {subject for subject, obj in graph.subject_objects(RDF.type)
                if str(obj) == BIBO_NS + "Journal"}
    publications = {
        subject for subject, obj in graph.subject_objects(RDF.type)
        if str(obj).startswith(BIBO_NS)
    } - journals
    return {
        "triples": len(graph),
        "personas": count_type(FOAF.Person),
        "publicaciones": len(publications),
        "revistas": count_type(Namespace(BIBO_NS).Journal),
        "temas": len(set(graph.objects(None, DC.subject))),
        "membresias": count_type(Namespace("https://www.w3.org/ns/org#").Membership),
        "organizaciones": count_type(FOAF.Organization),
        "roles": count_type(Namespace("https://www.w3.org/ns/org#").Role),
        "dc_creator": len(list(graph.subject_objects(DC.creator))),
        "dc_ispartof": len(list(graph.subject_objects(DC.isPartOf))),
        "dc_subject": len(list(graph.subject_objects(DC.subject))),
        "org_member": len(list(graph.subject_objects(Namespace("https://www.w3.org/ns/org#").member))),
        "org_organization": len(list(graph.subject_objects(Namespace("https://www.w3.org/ns/org#").organization))),
        "org_role": len(list(graph.subject_objects(Namespace("https://www.w3.org/ns/org#").role))),
        "dc_publisher": len(list(graph.subject_objects(DC.publisher))),
    }


def fig_schema(stats: dict[str, int]) -> str:
    """Modelo conceptual. Trazo continuo = instanciado; discontinuo = declarado sin datos."""
    fmt = lambda n: f"{n:,}".replace(",", ".")

    def node(nid: str, title: str, sub: str, accent: str, fill: str, dashed: bool = False) -> str:
        style = "rounded,filled" + (",dashed" if dashed else "")
        return (
            f'  {nid} [label={html_label(title, sub, color=accent)}, style="{style}", '
            f'fillcolor="{fill}", color="{accent}", penwidth=1.8, width=2.5];'
        )

    nodes = [
        node("persona", "Persona", f"foaf:Person · {fmt(stats['personas'])}", C_PERSON, "#E8EEF6"),
        node("publicacion", "Publicación", f"bibo:Document · {fmt(stats['publicaciones'])}", C_ARTICLE, "#DDF2E5"),
        node("revista", "Revista", f"bibo:Journal · {fmt(stats['revistas'])}", C_JOURNAL, "#FCEEDC"),
        node("tema", "Tema", f"skos:Concept · {fmt(stats['temas'])}", C_TOPIC, "#EDE5F8"),
        node("membresia", "Membresía", f"org:Membership · {fmt(stats['membresias'])}", C_ORG, "#FDF0F2"),
        node("organizacion", "Organización", f"foaf:Organization · {fmt(stats['organizaciones'])}", C_ORG, "#FDF0F2"),
        node("rol", "Rol", f"org:Role · {fmt(stats['roles'])}", C_ORG, "white", dashed=True),
    ]

    edges = [
        f'  persona -> publicacion [label="dc:creator\\n{fmt(stats["dc_creator"])}", color="{C_PERSON}", penwidth=3.0];',
        f'  publicacion -> revista [label="dc:isPartOf\\n{fmt(stats["dc_ispartof"])}", color="{C_JOURNAL}", penwidth=1.8];',
        f'  publicacion -> tema [label="dc:subject\\n{fmt(stats["dc_subject"])}", color="{C_TOPIC}", penwidth=1.8];',
        f'  publicacion -> organizacion [label="dc:publisher\\n{fmt(stats["dc_publisher"])}", color="{C_MUTED}", style=dotted, fontcolor="#64748B"];',
        f'  membresia -> persona [label="org:member\\n{fmt(stats["org_member"])}", color="{C_ORG}", penwidth=1.8, fontcolor="{C_ORG}", constraint=false];',
        f'  membresia -> organizacion [label="org:organization\\n{fmt(stats["org_organization"])}", color="{C_ORG}", penwidth=1.8, fontcolor="{C_ORG}"];',
        f'  membresia -> rol [label="org:role\\n{fmt(stats["org_role"])}", color="{C_ORG}", style=dashed, fontcolor="{C_ORG}"];',
    ]

    def chip(color: str, text: str) -> str:
        return (f'<TD ALIGN="LEFT"><FONT POINT-SIZE="12" COLOR="{color}">&#9679;</FONT>'
                f'<FONT POINT-SIZE="11" COLOR="#475569"> {text}</FONT></TD>')

    legend = f'''<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="6">
      <TR>
        {chip(C_PERSON, "agentes")}
        {chip(C_ARTICLE, "publicaciones")}
        {chip(C_JOURNAL, "revistas")}
        {chip(C_TOPIC, "temas")}
        {chip(C_ORG, "organización y roles")}
      </TR>
      <TR><TD COLSPAN="5" ALIGN="LEFT"><FONT POINT-SIZE="10" COLOR="#64748B">Grafo bibliográfico IDEArq · ontología v6 · {fmt(stats["triples"])} triples.  Trazo continuo: instanciado (recuento real).  Trazo discontinuo: declarado sin instancias.</FONT></TD></TR>
    </TABLE>>'''

    return f'''
digraph esquema {{
  graph [rankdir=TB, bgcolor="white", pad=0.4, nodesep=0.55, ranksep=0.8,
         splines=true, fontname="{FONT}", newrank=true,
         label={legend}, labelloc="b", labeljust="c"];
  node  [shape=box, fontname="{FONT}", margin="0.16,0.10"];
  edge  [fontname="{FONT}", fontsize=10, color="#64748B", arrowsize=0.65];

{chr(10).join(nodes)}

{chr(10).join(edges)}

  {{rank=same; persona;}}
  {{rank=same; publicacion; membresia;}}
  {{rank=same; revista; tema; organizacion; rol;}}
}}
'''


# ─────────────────────────────────────────────────────────────────────────────
# Figura 2 — Ego-network real
# ─────────────────────────────────────────────────────────────────────────────
# Perfil diapositiva (por defecto): pocos nodos y texto grande.
# Perfil detalle: red completa, para anexos o consulta en pantalla.
PROFILES = {
    "slide":  dict(articulos=5, coautores=5, revistas=0, temas=0,
                   f_autor=22, f_articulo=15, f_coautor=13, f_revista=12,
                   r_inner=3.8, r_outer=6.8, x_scale=1.25),
    "detalle": dict(articulos=6, coautores=8, revistas=4, temas=4,
                    f_autor=15, f_articulo=11, f_coautor=10, f_revista=9.5,
                    r_inner=3.6, r_outer=7.6, x_scale=1.30),
}
PROFILE = "slide"

# Autores "de casa": nombres reconocibles en arqueologia peninsular.
PREFERRED_AUTHORS = [
    "Gonzalo Aranda Jiménez",
    "Miriam Cubas",
    "Leonardo García Sanjuán",
    "Pablo Arias Cabal",
]


def pick_author(g: Graph, wanted: str | None) -> tuple[URIRef, str]:
    """Autor central: el pedido, uno de los preferidos, o el de 8-10 articulos."""
    by_name = {str(n).strip().lower(): (p, str(n)) for p, n in g.subject_objects(FOAF.name)}

    if wanted:
        found = by_name.get(wanted.strip().lower())
        if not found:
            raise SystemExit(f"Autor no encontrado en el grafo: {wanted}")
        return found

    for candidate in PREFERRED_AUTHORS:
        found = by_name.get(candidate.strip().lower())
        if found:
            return found

    query = """
    PREFIX dc: <http://purl.org/dc/terms/>
    PREFIX foaf: <http://xmlns.com/foaf/0.1/>
    SELECT ?person ?name (COUNT(DISTINCT ?a) AS ?n) WHERE {
      ?a dc:creator ?person . ?person foaf:name ?name
    } GROUP BY ?person ?name ORDER BY DESC(?n)
    """
    for row in g.query(query):
        if 8 <= int(row.n) <= 10:
            return row.person, str(row.name)
    raise SystemExit("No se encontro un autor adecuado")


class Node:
    """Nodo con tamano estimado, para resolver solapes sin libgts."""

    __slots__ = ("id", "label", "fill", "border", "shape", "w", "h", "kind", "angle", "pos")

    def __init__(self, nid, label, fill, border, shape, w, h, kind="box", angle=0.0):
        self.id, self.label = nid, label
        self.fill, self.border, self.shape = fill, border, shape
        self.w, self.h, self.kind = w, h, kind
        self.angle = angle
        self.pos = (0.0, 0.0)


def _text_width(text: str, size: float) -> float:
    """Ancho aproximado en pulgadas de una linea de texto en Arial."""
    return 0.0072 * size * len(text) + 0.10


def _wrap(text: str, width: int, max_lines: int = 2) -> list[str]:
    """Parte el texto en lineas de <= width caracteres, sin perder el final."""
    words, lines, current = str(text).split(), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[: max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    return [line[: width - 1].rstrip() + "…" if len(line) > width else line for line in lines]


def _radial_layout(nodes: list[Node], links: list[tuple[str, str]]) -> None:
    """Layout radial determinista: autor en el centro, articulos en anillo,
    y cada satelite en el angulo medio de los articulos a los que se conecta."""
    from math import atan2, cos, hypot, pi, sin

    centre = nodes[0]
    articles = [n for n in nodes if n.kind == "articulo"]
    satellites = [n for n in nodes if n.kind in ("coautor", "revista", "tema")]

    r_inner = PROFILES[PROFILE]["r_inner"]
    step = 2 * pi / len(articles)
    article_angle: dict[str, float] = {}
    for i, node in enumerate(articles):
        theta = pi / 2 - i * step
        node.angle = theta
        article_angle[node.id] = theta
        node_x, node_y = r_inner * cos(theta), r_inner * sin(theta)
        node.pos = (node_x * PROFILES[PROFILE]["x_scale"], node_y)

    # Angulos de cada satelite segun los articulos con los que conecta
    neighbours: dict[str, list[str]] = defaultdict(list)
    for u, v in links:
        neighbours[u].append(v)
        neighbours[v].append(u)

    for sat in satellites:
        conns = [article_angle[n] for n in neighbours.get(sat.id, []) if n in article_angle]
        if conns:
            sat.angle = atan2(sum(sin(a) for a in conns), sum(cos(a) for a in conns))
        else:
            sat.angle = 0.0

    # Anillo exterior: separacion angular minima segun el ancho de cada nodo
    r_outer = PROFILES[PROFILE]["r_outer"]
    sats = sorted(satellites, key=lambda n: n.angle)
    if not sats:
        centre.pos = (0.0, 0.0)
        return
    unwrapped = [sats[0].angle]
    for sat in sats[1:]:
        angle = sat.angle
        while angle < unwrapped[-1] - 1e-9:
            angle += 2 * pi
        unwrapped.append(angle)

    def need_between(a, b):
        return ((a.w + b.w) / 2 + 0.26) / r_outer

    for _ in range(400):
        moved = False
        for i in range(len(sats) - 1):
            need = need_between(sats[i], sats[i + 1])
            if unwrapped[i + 1] - unwrapped[i] < need:
                unwrapped[i + 1] = unwrapped[i] + need
                moved = True
        need = need_between(sats[-1], sats[0])
        if (unwrapped[0] + 2 * pi) - unwrapped[-1] < need:
            unwrapped[-1] = unwrapped[0] + 2 * pi - need
            moved = True
        if not moved:
            break

    for sat, angle in zip(sats, unwrapped):
        sat.angle = angle

    for sat in satellites:
        x = r_outer * cos(sat.angle) * PROFILES[PROFILE]["x_scale"]
        y = r_outer * sin(sat.angle)
        sat.pos = (x, y)

    centre.pos = (0.0, 0.0)


def fig_ego(g: Graph, person: URIRef, name: str) -> str:
    prof = PROFILES[PROFILE]
    # Orden total (fecha, uri): dos ejecuciones producen exactamente el mismo grafo.
    articles = sorted(
        {a for a in g.subjects(DC.creator, person) if (a, RDF.type, BIBO.AcademicArticle) in g},
        key=lambda a: (str(g.value(a, DC.issued) or ""), str(a)),
        reverse=True,
    )[:prof["articulos"]]
    art_titles = {a: str(g.value(a, DC.title) or "Sin titulo") for a in articles}

    shared: Counter = Counter()
    for a in articles:
        for other in g.objects(a, DC.creator):
            if other != person:
                shared[other] += 1
    ranked_shared = sorted(shared.items(), key=lambda kv: (-kv[1], str(kv[0])))
    coauthors = [c for c, _ in ranked_shared[:prof["coautores"]]]
    coauthor_names = {c: str(g.value(c, FOAF.name) or "") for c in coauthors}

    journals: Counter = Counter()
    topics: Counter = Counter()
    for a in articles:
        journals.update(g.objects(a, DC.isPartOf))
        topics.update(g.objects(a, DC.subject))
    topic_names = {
        t: str(g.value(t, SKOS.prefLabel) or str(t).rsplit("/", 1)[-1].replace("_", " "))
        for t in topics
    }

    nodes: list[Node] = []
    links: list[tuple[str, str, str, float]] = []

    central = Node("autor", "", C_PERSON, C_PERSON, "box", 3.1, 0.78, "autor")
    nodes.append(central)

    for a in articles:
        year = g.value(a, DC.issued)
        lines = _wrap(art_titles[a], 24, max_lines=2)
        label = "<B>" + "<BR/>".join(
            f'<FONT POINT-SIZE="{prof["f_articulo"]}" COLOR="{C_TEXT}">{esc(line)}</FONT>' for line in lines
        ) + "</B>"
        label += f'<BR/><FONT POINT-SIZE="{prof["f_articulo"] - 3}" COLOR="#64748B">{str(year)[:4] if year else "s. f."}</FONT>'
        width = max(_text_width(line, prof["f_articulo"]) for line in lines) + 0.34
        height = 0.22 * len(lines) + 0.30
        nodes.append(Node(str(a), f"<{label}>", "#DDF2E5", C_ARTICLE, "note", width, height, "articulo"))
        links.append(("autor", str(a), C_PERSON, 2.4))

    for c in coauthors:
        cname = trunc(coauthor_names[c] or "?", 22)
        if shared[c] > 1:
            cname = f"{cname} ({shared[c]})"
        label = f'<B><FONT POINT-SIZE="{prof["f_coautor"]}" COLOR="{C_TEXT}">{esc(cname)}</FONT></B>'
        nodes.append(Node(str(c), f"<{label}>", "#E8F1FB", C_COAUTHOR, "box",
                          _text_width(cname, prof["f_coautor"]) + 0.30, 0.36, "coautor"))
        for a in articles:
            if (a, DC.creator, c) in g:
                links.append((str(c), str(a), C_MUTED, 1.0))

    for j, count in sorted(journals.items(), key=lambda kv: (-kv[1], str(kv[0])))[:prof["revistas"]]:
        jname = trunc(str(g.value(j, DC.title) or j), 22)
        label = (f'<B><FONT POINT-SIZE="{prof["f_revista"]}" COLOR="{C_TEXT}">{esc(jname)}</FONT></B>'
                 f'<BR/><FONT POINT-SIZE="8" COLOR="#8A5A18">{count} art.</FONT>')
        nodes.append(Node(str(j), f"<{label}>", "#FCEEDC", C_JOURNAL, "box",
                          _text_width(jname, prof["f_revista"]) + 0.34, 0.44, "revista"))
        for a in articles:
            if (a, DC.isPartOf, j) in g:
                links.append((str(a), str(j), C_JOURNAL, 1.2))

    for t, _ in sorted(topics.items(), key=lambda kv: (-kv[1], str(kv[0])))[:prof["temas"]]:
        tname = trunc(topic_names[t], 22)
        label = f'<FONT POINT-SIZE="{prof["f_revista"]}" COLOR="#4C3A6B">{esc(tname)}</FONT>'
        nodes.append(Node(str(t), f"<{label}>", "#EDE5F8", C_TOPIC, "box",
                          _text_width(tname, prof["f_revista"]) + 0.38, 0.34, "tema"))
        for a in articles:
            if (a, DC.subject, t) in g:
                links.append((str(a), str(t), C_TOPIC, 1.1))

    links = [l for l in links if l[0] in {n.id for n in nodes} and l[1] in {n.id for n in nodes}]
    _radial_layout(nodes, [(u, v) for u, v, _, _ in links])

    centre_label = html_label(trunc(name, 24), f"{len(articles)} artículos en IDEArq", size=prof["f_autor"],
                              color="white", sub_color="#CBD5E1", sub_size=9.5)
    central.label = centre_label

    node_lines, edge_lines = [], []
    for n in nodes:
        x, y = getattr(n, "pos")
        node_lines.append(
            f'  "{n.id}" [label={n.label}, shape={n.shape}, style="rounded,filled", '
            f'fillcolor="{n.fill}", color="{n.border}", penwidth=1.3, '
            f'width={n.w:.2f}, height={n.h:.2f}, pos="{x * 72:.2f},{y * 72:.2f}!", pin=true];'
        )
    for u, v, color, width in links:
        edge_lines.append(
            f'  "{u}" -- "{v}" [color="{color}", penwidth={width}, arrowsize=0.45];'
        )

    kinds = {n.kind for n in nodes}
    chips = {
        "autor": (C_PERSON, "autor"),
        "coautor": (C_COAUTHOR, "coautor"),
        "articulo": (C_ARTICLE, "artículo"),
        "revista": (C_JOURNAL, "revista"),
        "tema": (C_TOPIC, "tema"),
    }
    cells = "".join(
        f'<TD ALIGN="LEFT"><FONT POINT-SIZE="15" COLOR="{color}">&#9679;</FONT>'
        f'<FONT POINT-SIZE="14" COLOR="#475569"> {text}</FONT></TD>'
        for kind, (color, text) in chips.items() if kind in kinds
    )
    legend = ("<<TABLE BORDER=\"0\" CELLBORDER=\"0\" CELLSPACING=\"0\" CELLPADDING=\"6\">"
              f"<TR>{cells}</TR></TABLE>>")

    return f'''
graph ego {{
  graph [splines=true, bgcolor="white", pad=0.35, fontname="{FONT}",
         label={legend}, labelloc="b", labeljust="c", outputorder=edgesfirst];
  node  [fontname="{FONT}", margin="0.08,0.05"];
  edge  [fontname="{FONT}"];

{chr(10).join(node_lines)}

{chr(10).join(edge_lines)}
}}
'''


# ─────────────────────────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--author", help="nombre exacto del autor central (por defecto: auto)")
    parser.add_argument("--detalle", action="store_true",
                        help="perfil detallado (red completa) en vez del perfil diapositiva")
    args = parser.parse_args()

    global PROFILE
    PROFILE = "detalle" if args.detalle else "slide"

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Cargando grafo ...")
    graph = Graph()
    graph.parse(str(NT_FILE), format="nt")
    print(f"  {len(graph):,} triples")
    stats = graph_stats(NT_FILE)

    print("Figura 1 — esquema ontologico")
    render(fig_schema(stats), OUT_DIR / "esquema-ontologia", engine="dot")

    person, name = pick_author(graph, args.author)
    print(f"Figura 2 — ego-network de {name}")
    render(fig_ego(graph, person, name), OUT_DIR / f"ego-network-{slug(name)}",
           engine="neato -n2", png_width=3200)


if __name__ == "__main__":
    main()
