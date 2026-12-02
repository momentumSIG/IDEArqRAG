# Figuras del grafo bibliográfico

Imágenes para diapositivas, generadas desde
`data/biblio-graph/idearq-graph-instances-dedup-v3.nt`.

| Archivo | Contenido |
|---|---|
| `esquema-ontologia.{svg,png}` | Modelo conceptual: clases y propiedades de la ontología v6, con recuentos reales |
| `ego-network-<autor>.{svg,png}` | Subgrafo real de un autor: artículos, coautores, revistas y temas |

Los `.dot` son las fuentes Graphviz; se pueden editar a mano sin tocar el script.

## Regenerar

```bash
.venv-graph/bin/python notebooks/graph/figuras_grafo.py                 # perfil diapositiva
.venv-graph/bin/python notebooks/graph/figuras_grafo.py --detalle       # red completa
.venv-graph/bin/python notebooks/graph/figuras_grafo.py --author "Miriam Cubas"
```

Requiere `dot`/`neato` y `rsvg-convert` en el PATH. La generación es determinista:
dos ejecuciones producen el mismo `.dot`.

## Perfiles de densidad

- **`slide`** (por defecto): 5 artículos, 5 coautores, sin revistas ni temas, texto a
  15-22 pt. Es el que se lee proyectado.
- **`detalle`**: 6 artículos, 8 coautores, 4 revistas y 4 temas, texto a 9-11 pt.
  Para anexos o consulta en pantalla, no para diapositiva.

El layout radial es propio (no usa `sfdp`): el autor va al centro, los artículos en un
anillo y cada satélite en el ángulo medio de los artículos a los que conecta. Se hace
así porque este build de Graphviz no incluye `libgts` y `overlap=false` falla.

## Convenciones de las figuras

- **Trazo continuo**: propiedad instanciada en el grafo, con recuento real.
- **Trazo discontinuo**: propiedad declarada en la ontología pero sin instancias.
- PNG a 3200 px de ancho; SVG para escalar sin pérdida en la presentación.

## Estado del modelo organizativo

Desde el enriquecimiento con OpenAlex (`scripts/enrich_afiliaciones_openalex.py`)
la capa organizativa **sí tiene datos** (22.938 triples, 1.048 personas con al
menos una institución):

| Nodo | Instancias |
|---|---|
| `foaf:Organization` | 318 (todas con URI de ROR) |
| `org:Membership` | 1.697 |
| `org:Role` | **0** |

`org:Role` sigue vacío porque **no hay fuente de datos**: OpenAlex publica la
institución de cada autoría, pero no su rol dentro de ella. Para poblarlo haría
falta un fichero de roles (investigador, técnico, director…) o un mapeo desde los
tipos de autoría de BIBO (`bibo:contributorList`, `bibo:editorList`), que tampoco
están instanciados en el grafo.

`org:organization`, la propiedad que une `org:Membership` con la organización, no
existía en `idearq-biblio-v6.ttl` y se añadió para que el patrón n-ario de
membresía fuera consultable.

Los recuentos de la figura **se leen del grafo** (`graph_stats()`), no están escritos
a mano: al regenerar tras cambiar el grafo, las cifras se actualizan solas.
