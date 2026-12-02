# Subagente SIG — análisis y hallazgos (2026-11-03)

> Documento de trabajo de la sesión del 30-oct al 3-nov-2026. Recoge las
> comparativas Route B vs agente SIG, los métodos de cálculo, las fuentes del
> IGN y los resultados de Q7, Q11, Q14, Q15 y Ca Na Costa.
>
> Documentos relacionados:
> - `docs/gis-agent-guia.md` — guía sencilla y §12 con Q2/Q20/Q33/Q34.
> - `docs/gis-subagent.md` — guía técnica y comandos.
> - `data/geo/SOURCES.md` — fuentes y licencias.
> - `odd/tasks/gis-subagent.md` — backlog y log.

## 1. Resumen ejecutivo

- **Route B y el agente SIG calculan con Python**, no con el LLM. El LLM de
  Route B redacta la respuesta final; el LLM del agente elige el comando y
  explica el JSON. Ninguno hace la aritmética.
- **El agente es más transparente**: enseña el comando exacto, el JSON, la
  fuente, el método y el CRS. Route B devuelve una respuesta redactada a partir
  del contexto; el cálculo queda dentro de `RouteResult`.
- **La fuente de topónimos es la API-Features del IGN**: colecciones `nuc`
  (37.497 núcleos de población) y `administrativeunit` (52 provincias). Se
  descargan **solo atributos** (`skipGeometry=true`); la base guarda **puntos**.
  `namedplace` no se usa como fuente principal.
- **Q7**: el gold dice 80.000 BP, pero `gold_docs.bp_max=44800` por una
  limitación del parser de fechas; no es un typo del gold.
- **Q11 y Q15**: `vector` ya tiene hit@10 y MRR = 1,0. Rerank, multiquery e
  híbrido no mejoran; algunas variantes empeoran.
- **Q14**: `gte + geo_route` y `gte + vector` recuperan el PDF correcto
  (hit@10=1,0, MRR=0,25) pero las respuestas no dan la fecha exacta del gold.
- **Q15**: el problema no es el retrieval, es la cobertura del contexto. La
  respuesta menciona como máximo 5 de los 17 yacimientos del gold.
- **Híbrido vs cross-lingual**: no siempre coincide. 10 casos de empeoramiento
  son cross-lingual, pero 22 cross-lingual no empeoran y 4 de misma lengua sí
  empeoran.
- **Ca Na Costa**: Route B lista 3 yacimientos y omite el de referencia (0 km);
  el agente lista 4 e incluye Ca Na Costa. El gold incluye 4.

## 2. Fuente de datos: API-Features del IGN

`https://api-features.ign.es` es un servicio **OGC API-Features** del Instituto
Geográfico Nacional. No es un fichero: es una API REST que devuelve GeoJSON.

### 2.1 Colecciones usadas

| Colección | Contenido | Registros | Uso |
|---|---|---:|---|
| `nuc` | Núcleos de población del INE | **37.497** | nombres, lat/lon, habitantes, `cpro`, `capital` |
| `administrativeunit` | Unidades administrativas | **53** (52 provincias + “Territorios no asociados”) | `nameunit`, `nationalcode` para mapear provincias |

Consultas:

```text
/collections/nuc/items?f=json&skipGeometry=true&limit=10000&offset=…
/collections/administrativeunit/items?f=json&skipGeometry=true&nationallevelname=Provincia&limit=100
```

### 2.2 Qué se descarga exactamente

- **Solo atributos**, porque se usa `skipGeometry=true`.
- **No se descargan polígonos** de `nuc` ni de `administrativeunit`.
- `gazetteer.db` guarda **puntos** (`lat`, `lon`), no geometrías.
- Los polígonos de `provincias.gpkg` **no vienen del IGN**: vienen de
  **GISCO NUTS3 2024 1:1M**.
- La API nativa de `nuc` y `administrativeunit` **sí tiene polígonos**
  (`MultiPolygon`), pero no se usaron.

### 2.3 Por qué no `namedplace`

`namedplace` es el **NGBE**: **1.191.154** features de todo tipo de topónimos
(cabos, islas, montes, parajes…). Campos: `etiqueta`, `tipo`, `codigo_ngbe`,
`tiponombre`, `fuente`, `fecha`, geometría de punto.

No tiene `habitantes` ni `cpro`. No es un gazetteer de núcleos de población; es
un diccionario de topónimos. Usarlo como fuente principal añadiría 1,19 M de
features y ruido, sin población ni provincia. `nuc` tiene exactamente los campos
necesarios. `namedplace` podría ser una fuente secundaria de alias o topónimos
físicos en el futuro.

### 2.4 Caché resultante

```text
data/geo/cache/gazetteer.db
  37.880 variantes = 37.497 núcleos + 52 provincias (nombres bilingües separados)
  columnas: id, name, ascii, alts, lat, lon, fclass, fcode, admin1,
            population, norm_name, norm_ascii
```

La fila de provincia usa las coordenadas del núcleo capital como punto de
referencia; no es el polígono provincial.

## 3. Quién calcula: Route B vs agente SIG

| | Route B (`src/geo_route.py`) | Agente SIG |
|---|---|---|
| **Aritmética** | Python: `_haversine_km`, filtros, orden, agrupación | Python: `haversine_km`, `geopandas`, `shapely`, `pyproj` |
| **LLM** | Redacta la respuesta final a partir del contexto | Elige el comando, lee el JSON y explica |
| **Datos** | Weaviate (corpus indexado) + PDFs | `gazetteer.db` + `provincias.gpkg` + `c14_v2.geojson` |
| **Depende de** | Weaviate vivo + lectura correcta del contexto | Comando correcto + datos en la caché |
| **Salida** | Respuesta RAG | Cifra + fuente + método + CRS |
| **Ventaja** | Corpus, cronología C14, PDFs, respuesta final | Buffers, nearest, provincia por polígono, capas arbitrarias |
| **Límite** | Ligado al corpus/Weaviate | No consulta Weaviate ni PDFs |

**Transparencia del agente:** muestra el comando, el JSON, `source`, `method`,
`crs` y `warnings`; se puede repetir y auditar. Route B puede recuperar bien y
el LLM omitir o mezclar un dato (ver Q7 y Ca Na Costa).

### 3.1 Qué es un CLI

**CLI = Command Line Interface**: programa que se ejecuta en la terminal con
argumentos. No es un LLM ni una interfaz gráfica.

```bash
python -m src.gis.cli distance "Jaén" --to 38.010115,-3.364525
```

Salida: `46.32 km`. El agente ejecuta ese programa mediante la shell y lee el
JSON. Los comandos GIS son subcomandos del CLI (`resolve`, `distance`, `buffer`,
`within`, `nearest`, `join-admin`), no comandos `/` de OpenCode.

## 4. Métodos de distancia

| Comando | Método | Dónde |
|---|---|---|
| `distance` | **Haversine** (esfera) | `src/gis/distance.py` |
| `within` | **Haversine** sobre punto representativo | `src/gis/geometry.py` |
| `nearest` | **Euclídea en CRS proyectado** (`sjoin_nearest`) | `src/gis/geometry.py` |
| `buffer` | Buffer en CRS proyectado (Shapely/GEOS) | `src/gis/geometry.py` |
| Route B | **Haversine** (`_haversine_km`) | `src/geo_route.py` |

### 4.1 Haversine

```text
a = sin²(Δφ/2) + cos(φ1)·cos(φ2)·sin²(Δλ/2)
d = 2·R·asin(√a),  R = 6371 km
```

- Asume esfera; error típico 0,07–0,16 % en nuestros casos.
- Solo stdlib; funciona en `env_rag`.
- Consistente con Route B.

### 4.2 pyproj

`pyproj.Geod.inv` calcula la geodésica sobre el elipsoide WGS84. Más preciso,
pero requiere `pyproj` (está en `env_gis`, no en `env_rag`).

Diferencias medidas:

| Distancia | Haversine | Geodésica | Diferencia |
|---|---:|---:|---:|
| Jaén → Eras del Alcázar | 46,317 km | 46,360 km | 43 m |
| Ca Na Costa → Cap de Barbaria II | 8,938 km | 8,932 km | 6 m |
| Ca Na Costa → Sa Cala | 9,819 km | 9,834 km | 16 m |
| Ca Na Costa → Can Sergent I | 18,854 km | 18,842 km | 13 m |

No compensa cambiar: la incertidumbre de las coordenadas y el gold (“about
50 km”) pesan más que 6–43 m.

### 4.3 `nearest` y CRS

`nearest` proyecta a un CRS métrico y usa `geopandas.sjoin_nearest` con
`distance_col="distance_m"`. **No usa lat/lon directamente** porque
`sjoin_nearest` mide en unidades del CRS: en EPSG:4326 serían grados, y un grado
de longitud no mide lo mismo en Jaén (~87,7 km) que en el ecuador (~111,3 km).

El CRS se elige por el **centroide de la capa de entrada**:

- `c14_v2.geojson` completo: centroide `-3.64765, 40.55413` → **EPSG:25830**.
- Solo Can Gelats: `2.78828, 41.92789` → **EPSG:25831**.

Can Gelats → Girona:

| CRS / método | Distancia |
|---|---:|
| EPSG:25830 (UTM 30N) | 6,707 km |
| EPSG:25831 (UTM 31N) | 6,688 km |
| Haversine | 6,694 km |
| Geodésica WGS84 | 6,691 km |

La diferencia 25830 vs 25831 es de **19 m**; no cambia que Girona sea la capital
más cercana. `buffer` acepta `--metric-crs`; `nearest` todavía no.

## 5. Q7 — `bp_max=44800` vs gold 80000

**Pregunta:** “Yacimiento con la datación radiocarbónica más antigua de las Islas
Baleares.”
**Gold:** `Cova de Moleta (Sóller), 80000 BP`.

El GeoJSON de Cova de Moleta (id 11651) contiene:

```text
Y1f     80000±        sobre Carbonato
QL128   58000±        sobre Carbonato
QL127   48000±        sobre Carbonato
HAR2911 44800±1600    B.P. sobre Hueso
```

El parser (`scripts/backfill_c14_dates.py`, `parse_c14_values`) exige
`±<dígitos>`:

```python
_C14_VALUE_RE = re.compile(r"(\d{3,5})\s*(?:±|\+/-)\s*(\d+)")
```

Las tres primeras entradas no tienen incertidumbre numérica y se descartan. La
única bien formada es `44800±1600`, por eso `bp_max=44800`.

El gold tiene `answer_bp=80000` y `gold_docs.bp_max=44800`; su nota dice:
*“GT located in the GeoJSON by exact date (80000 BP) plus site name…”*. **No es
un typo del gold**: es una inconsistencia del parser. Si se aceptara `±` sin
incertidumbre, `bp_max` sería 80000.

**Respuesta de `geo_route`** (`gte + Phi-4-mini + zero_shot + 0.3`, sin rerank;
hit@10=1,0, MRR=1,0):

> El yacimiento con la datación radiocarbónica más antigua de las Islas Baleares
> es la Cova de Moleta, con una datación de 25.700 años BP sobre carbonato
> (QL128)… Esta datación corresponde a la radiocarbónica QL128, que se encuentra
> en el rango de 58.000 ± 1600 BP sobre hueso (HAR2911)… la datación QL128 es la
> más confiable y antigua… La ubicación de la Cova de Moleta es Sóller… latitud
> 39.78269 y longitud 2.66224.

**Diagnóstico:** recupera el sitio correcto, pero la respuesta generada **no da
el gold**: mezcla 25.700, 58.000 y 32.790 BP. Es un caso de “retrieval correcto,
generación incorrecta”.

## 6. Q14 — `gte + geo_route` vs `gte + vector`

**Combinación:** `gte-multilingual-base` + `Phi-4-mini` + `zero_shot` +
`temperature=0.3`, sin rerank.
**Métricas:** ambas hit@10=1,0, MRR=0,25.

**`geo_route`:**

> As datas mais antigas da extração de sílex na península central são indicadas
> por evidências de explorações do Pleistoceno, especificamente mencionadas em
> works como de Baena et al., de 2011. No obstante, evidências dispersas para o
> Mesolítico e algumas minas neolíticas do Sexto milenio cal AC… também são
> referenciadas… as evidências do Pleistoceno representam as datas mais antigas
> registradas para a extração de sílex nesta região.

**`vector`:**

> As datas mais antigas da extração de sílex na península central são indicadas
> por evidências de explorações do Pleistoceno, embora sejam esparsas e
> ocasionalmente ambiguas… há menções de algumas minas neolíticas do Sexto
> milenio cal AC… é difícil estabelecer sequências detalhadas para cada
> yacimento…

**Gold:** Casa Montero (Madrid), **6200 ± 40 BP (Beta-295152)**, con probabilidad
del 65 % de que los episodios mineros ocurrieran entre **5327–5215 cal BC (1σ)**.

**Diagnóstico:** ambas recuperan el PDF correcto
(`903_La_cronologia_absoluta_de_la_mineria_2015.pdf`) pero ninguna da la fecha
exacta. Q14 es una pregunta **a medias**.

## 7. Q11 — vector vs `mq_hybrid_0.5` con rerank

**Pregunta:** “Principales yacimientos de la Segunda Edad del Hierro en la
provincia de León.”

| Combinación | hit@10 | MRR |
|---|---:|---:|
| `vector` (e5 + Phi-4-mini + zero_shot + 0.3) | 1,00 | **1,00** |
| `hybrid_0.3` | 1,00 | 0,25 |
| `hybrid_0.5` / `hybrid_0.7` | 1,00 | 1,00 |
| `mq_hybrid_0.5` phi, sin rerank | 1,00 | 0,639 |
| `mq_hybrid_0.5` phi, **con rerank** | 1,00 | **0,824** |
| `mq_hybrid_0.5` llama, sin rerank | 1,00 | 0,806 |
| `mq_hybrid_0.5` llama, **con rerank** | 1,00 | **0,708** |

**Lectura:** `vector` ya es perfecto. `mq_hybrid_0.5` mejora con rerank en phi
(0,639→0,824) pero sigue por debajo de `vector` (1,00). En llama, el rerank
empeora (0,806→0,708). El rerank solo ayuda a variantes que parten peor y no
supera a `vector`.

## 8. Q15 — por qué no mejora

**Pregunta:** “Sitios arqueológicos calcolíticos da Península Ibérica onde foram
encontrados objetos de marfim.”
**Gold:** lista de 17 yacimientos únicos (Calcolítico antiguo + campaniforme).

- `vector` ya tiene **hit@10=1,0 y MRR=1,0** en e5 y gte. No hay margen de
  mejora.
- En 961 corridas (3 LLMs × 3 prompts × 3 temperaturas × estrategias), la
  respuesta menciona como máximo **5 de los 17** yacimientos del gold.
- El `source` de `eval_questions` apunta a `993_Bartelheim...`, pero **ese PDF no
  está en el corpus**. El gold real usa:
  - `825_2013.pdf`: cubre **13/17**.
  - `678_2009_2.pdf`: cubre Alcalar, Pedra do Ouro, Verdelha dos Ruivos.
  - Unión: **16/17**; falta Cerro de la Virgen.
- El contexto que se pasa al LLM no incluye la lista completa; por eso la
  respuesta es corta. **No es un problema de retrieval**, es de cobertura de
  contexto.

**Qué lo mejoraría:** recuperar más chunks de `825_2013` y `678_2009_2`, o
extracción table-aware; no rerank/híbrido.

**Respuesta `vector` (e5 + Phi-4-mini + zero_shot + 0.3):** lista El Campello,
Sobreira de Cima y Valencina de la Concepción; solo Valencina y Perdigões están
en el gold. Es una respuesta incompleta frente a la lista del gold.

## 9. Híbrido vs cross-lingual

Comparación `hybrid_0.5` vs `vector` en el fullgrid (gte y e5, sin rerank).
“Empeora” = baja MRR o hit@10. Lengua del artículo inferida de la primera
página/título; clasificación manual.

| | Híbrido **no** empeora | Híbrido **empeora** |
|---|---:|---:|
| **Misma lengua** | 18 | **4** |
| **Distinta lengua** | 22 | **10** |

**Conclusión:** el idioma distinto es un **factor de riesgo, no una causa
determinista**. Hay 10 casos cross-lingual que empeoran, pero 22 que no; y hay 4
casos de misma lengua que empeoran (Q22, Q31, Q32).

Casos de empeoramiento: Q3, Q13, Q14, Q18, Q22, Q23, Q26, Q27, Q28, Q31, Q32
(según embedding).

## 10. Ca Na Costa — Route B vs agente

**Pregunta:** “¿Qué yacimientos hay en un radio de 20 km del yacimiento de Ca Na
Costa?” (En el dataset es Q34; en la conversación se llamó Q2.)

**Route B:**

> Cap de Barbaria II: 8.9 km. Sa Cala: 9.8 km. Can Sergent I: 18.9 km. … No hay
> otros yacimientos mencionados dentro de un radio de 20 km del Ca Na Costa en
> el contexto proporcionado.

**Agente:**

| Yacimiento | km |
|---|---:|
| **Ca Na Costa** | **0.000** |
| Cap de Barbaria II | 8.938 |
| Sa Cala | 9.818 |
| Can Sergent I | 18.855 |

**Diagnóstico:** Route B lista **3** y omite Ca Na Costa; el agente lista **4** e
incluye la referencia a 0 km. El gold de Q34 incluye los 4. La omisión de Route B
es de generación/contexto, no de cálculo. Si se interpreta “excluyendo el propio
yacimiento”, 3 sería defendible; el gold incluye 4.

## 11. Preguntas “chulas” del agente

| Pregunta | Resultado |
|---|---|
| Buffer de 5 km sobre `c14_v2.geojson` | 4.478 → 4.478 polígonos; EPSG:25830; salida EPSG:4258; 2.239 sitios únicos |
| Capital más cercana a Eras del Alcázar | **Jaén**, 46.267 km (UTM 25830) |
| Provincia de Eras por polígono | **Jaén**, `province_source=polygon` |
| Join administrativo completo | 3.532 con provincia; 134 ajustadas; 946 sin provincia (Portugal/Andorra/fuera) |
| Yacimientos a <5 km de su capital más cercana | **57 únicos**; El Castillo 0.108 km de Burgos; Consejo Consultativo 0.174 de Zamora; Plaza de las Monjas 0.368 de Huelva |
| Capital más cercana a Can Gelats | **Girona**, 6.707 km (25830) / 6.688 km (25831) |

## 12. Lecciones para las diapositivas

1. “Route B y el agente calculan con Python; el LLM redacta o elige comandos, no
   hace aritmética.”
2. “El agente enseña el comando y el JSON; Route B enseña la respuesta final.”
3. “El IGN API-Features nos da atributos; la base guarda puntos. Los polígonos
   provinciales vienen de GISCO.”
4. “Haversine es una esfera; pyproj es el elipsoide. La diferencia es de 6–43 m
   en nuestros casos.”
5. “`nearest` proyecta a metros; en EPSG:4326 la distancia sería en grados.”
6. “Q7: el parser pierde `80000±` porque no hay número tras el `±`; por eso
   `bp_max=44800`.”
7. “Q11/Q15: `vector` ya es 1,0/1,0; rerank/híbrido/multiquery no mejoran y a
   veces empeoran.”
8. “Q15: el problema es la cobertura del contexto, no el retrieval.”
9. “Híbrido vs cross-lingual: 10 sí, 22 no; no es una regla.”
10. “Ca Na Costa: el agente da 4 (incluye la referencia); Route B da 3.”

## 13. Reproducibilidad

```bash
cd /mnt/netapp1/Store_CSIC/home/csic/usi/eag/idearq-rag

# Entornos
RAG=/mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/env_rag/bin/python
GIS=/mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/env_gis/bin/python

# Caché de topónimos (IGN API)
$RAG scripts/build_gazetteer.py --force

# Caché de provincias (GISCO)
$GIS scripts/build_admin_boundaries.py --force

# Tests
$RAG tests/test_gis.py
$GIS tests/test_gis_geometry.py
$RAG tests/test_geo_route.py

# Evaluación Route B Q1/Q33/Q34
$RAG scripts/eval_gis_gazetteer.py

# Agente
opencode run --agent gis --model opencode-go/deepseek-v4.1-flash --auto \
  "Load the gis skill. …"
```

## 14. Archivos relacionados

- `src/gis/cli.py` — comandos.
- `src/gis/distance.py` — haversine.
- `src/gis/geometry.py` — buffer, within, nearest, join-admin.
- `src/gis/gazetteer.py` — lectura del SQLite.
- `scripts/build_gazetteer.py` — API del IGN.
- `scripts/build_admin_boundaries.py` — GISCO.
- `scripts/eval_gis_gazetteer.py` — evaluación Q1/Q33/Q34.
- `docs/gis-agent-guia.md` — guía sencilla.
- `docs/gis-subagent.md` — guía técnica.
- `data/geo/SOURCES.md` — fuentes y licencias.
- `odd/tasks/gis-subagent.md` — backlog.
