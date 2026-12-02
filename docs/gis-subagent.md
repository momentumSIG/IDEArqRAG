# Subagente SIG — gazetteer, distancias, buffers y joins

Este documento describe lo que ya funciona. El agente OpenCode y la skill viven
en `.opencode/agents/gis.md` y `.opencode/skills/gis/SKILL.md`.

**Análisis detallado (30-oct / 3-nov-2026):**
[`docs/gis-agent-analisis-2026-11-03.md`](gis-agent-analisis-2026-11-03.md) —
Route B vs agente, Q7/Q11/Q14/Q15, Ca Na Costa, haversine/pyproj y CRS.

**Respuestas del agente (texto redactado por el LLM):**
[`docs/gis-agent-respuestas-2026-11-03.md`](gis-agent-respuestas-2026-11-03.md).

## Dos entornos, a propósito

| Entorno | Qué tiene | Para qué |
|---|---|---|
| `env_rag` | Python 3.12 + stack RAG | `resolve`, `distance`, evaluación |
| `env_gis` | Python 3.12 + geopandas/shapely/pyproj | `buffer`, `within`, `nearest`, `join-admin` |

`geopandas` **no** se instala en `env_rag`: el entorno de evaluación funciona y no
conviene romperlo por una dependencia que solo necesita el análisis geométrico.
El CLI importa `geometry.py` de forma perezosa, así que `resolve` y `distance`
siguen funcionando sin geopandas.

Crear `env_gis` (ya creado en Lustre):

```bash
BASE=/mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag
"$BASE/bin/uv" venv --python "$BASE/env_rag/bin/python" "$BASE/env_gis"
"$BASE/bin/uv" pip install --python "$BASE/env_gis/bin/python" geopandas pyogrio
```

## Comandos

```bash
# Resolver un topónimo (no descarga nada: lee la caché)
python -m src.gis.cli resolve "Jaén"
python -m src.gis.cli resolve "Jaén" --json

# Distancia de una ciudad a un punto (haversine, km)
python -m src.gis.cli distance "Jaén" --to 38.010115,-3.364525
python -m src.gis.cli distance "Jaén" --to 38.010115,-3.364525 --json

# Buffer de una capa vectorial (necesita env_gis)
python -m src.gis.cli buffer \
  --input data/ingesta/geojson/c14_v2.geojson \
  --distance-km 5 \
  --output /tmp/c14_5km.gpkg

# Qué features caen dentro de un radio
python -m src.gis.cli within \
  --input data/ingesta/geojson/c14_v2.geojson \
  --center 37.7651913,-3.7903594 --radius-km 30 \
  --output /tmp/c14_within30.gpkg --json

# "el más lejano": orden descendente
python -m src.gis.cli within \
  --input data/ingesta/geojson/c14_v2.geojson \
  --center 37.764576,-3.790869 --radius-km 10000 --order desc \
  --output /tmp/c14_furthest.gpkg --json

# El target más cercano para cada feature (k=1)
python -m src.gis.cli nearest \
  --input data/ingesta/geojson/c14_v2.geojson \
  --target /tmp/capitales.geojson \
  --output /tmp/c14_nearest_capital.gpkg

# Provincia automática por punto en polígono
python -m src.gis.cli join-admin \
  --input data/ingesta/geojson/c14_v2.geojson \
  --boundaries data/geo/cache/provincias.gpkg \
  --output /tmp/c14_prov.gpkg --json
```

## Política de CRS (importante)

- **Nunca se hace buffer en EPSG:4326**: el resultado serían grados, no metros.
- El buffer y `nearest` se calculan en un CRS proyectado elegido por el centroide:
  - Península y Baleares: `EPSG:25828`–`25831` (ETRS89 / UTM).
  - Canarias: `EPSG:4083` (REGCAN95 / UTM 28N).
  - Europa ancha: `EPSG:3035` (LAEA).
- La salida vuelve al CRS de entrada por defecto. `--output-crs` lo cambia;
  `--metric-crs` fuerza el CRS de cálculo.
- Para capas que mezclan península y Canarias, pasa `--metric-crs` explícito.
- `within` usa el punto representativo de cada geometría; para polígonos es una
  aproximación de proximidad, no una distancia polígono-polígono.
- `nearest` es k=1 y devuelve `distance_km`.
- `join-admin` usa `intersects`; los puntos costeros que caen fuera del polígono
  se ajustan a la provincia más cercana dentro de `--max-snap-km` (5 km por
  defecto) y se marcan con `province_source = "nearest"`.

## Caché de coordenadas y límites

- `data/geo/cache/gazetteer.db` (gitignored): **37.880 variantes** de 37.497 núcleos
  de población + 52 provincias, construidas desde la **API-Features del IGN**
  (`https://api-features.ign.es`, colecciones `nuc` y `administrativeunit`).
  Las filas de provincia usan las coordenadas del núcleo capital de la provincia
  como punto de referencia (sirven para resolver el nombre, no como polígono).
  Se construye con `python scripts/build_gazetteer.py`.
- `data/geo/cache/provincias.gpkg` (gitignored): 52 provincias (incluye Ceuta,
  Melilla y la agregación de islas de Baleares/Canarias) desde **Eurostat GISCO
  NUTS3 2024, 1:1M**. Se construye con `scripts/build_admin_boundaries.py`.
- El runtime **no** descarga: si falta una caché, el CLI falla con un mensaje que
  dice cómo construirla.
- Fuentes y licencias: ver `data/geo/SOURCES.md`.

### La fuente de topónimos es el IGN

- **IGN API-Features** es la fuente oficial: nombres en español y bilingües,
  población del INE, código de provincia y coordenadas ETRS89.
- La colección `nuc` trae **37.497 núcleos de población**; `administrativeunit`
  trae las **52 provincias**. El builder guarda una fila por variante bilingüe
  (`Alacant` y `Alicante`, por ejemplo) para que ambas se puedan buscar.
- **GeoNames** queda solo como plan B (`--source geonames`): útil sin red o para
  comparar. Ya no es la fuente por defecto.
- **GISCO** se mantiene para los límites provinciales porque es un fichero completo
  y versionado; la API del IGN también los expone y se puede migrar después.
- Diferencia de precisión: el núcleo del IGN da Jaén en `37.7645763, -3.790869297`;
  el CSV de capitales daba `37.7651913, -3.7903594`. La distancia a Eras del Alcázar
  cambia **~80 m** (46,32 vs 46,24 km). Para preguntas con gold «about 50 km» es
  irrelevante.

## Evaluación de la Opción 1 (gazetteer en `geo_route`)

`scripts/eval_gis_gazetteer.py` ejecuta Q1, Q33 y Q34 con
`GEO_USE_GAZETTEER=0` (CSV) y `1` (gazetteer) contra Weaviate:

```bash
env_rag/bin/python scripts/eval_gis_gazetteer.py
```

Resultado del 2026-10-26:

| Pregunta | CSV | Gazetteer |
|---|---|---|
| Q1 (más lejano de Jaén) | top1 Eras del Alcázar, 46,2 km | top1 Eras del Alcázar, 46,3 km |
| Q33 (radio 30 km) | 10 sitios | 10 sitios |
| Q34 (radio 20 km de Ca Na Costa) | 4 sitios | 4 sitios |

Las tres preguntas coinciden con el gold en ambos modos. El flag está **off por
defecto**; para activarlo: `GEO_USE_GAZETTEER=1`. Falta repetir la comparación
con las 34 preguntas antes de convertirlo en el comportamiento por defecto.

## Preguntas geo resueltas y gold (2026-10-26)

| Pregunta | Respuesta del agente | Gold | ¿Coincide? |
|---|---|---|---|
| Q2 — calcolítico más lejano de Jaén | Eras del Alcázar, 46,317 km | Eras del Alcázar (“about 50 km”) | sí |
| Q20 — neolíticos a <150 km de Casa Montero | 24 yacimientos | 23 en el texto; 24 aprobados (incluye Verdelpino) | sí, con matiz |
| Q33 — radio 30 km de Jaén | 10 yacimientos únicos | 10 yacimientos | sí (mismo conjunto) |
| Q34 — radio 20 km de Ca Na Costa | 4 yacimientos únicos | 4 yacimientos | sí (mismo conjunto) |

El detalle literal —pregunta, respuesta, gold completo con coordenadas, nota de
verificación y comando— está en **`docs/gis-agent-guia.md` §12**. Se lanzó Q20
además de Q2/Q33/Q34; Q5, Q6, Q18 y Q19 siguen sin lanzarse.

## Lo que falta

- Comando de cronología (`geo periods`, `geo dates`), reutilizando
  `parse_c14_values`; aparcado como T8.
- Decidir si `GEO_USE_GAZETTEER=1` pasa a ser el defecto tras la eval completa.
- Municipios/comunidades (GISCO NUTS2/NUTS3 o IGN) y límites de mayor precisión.
- Preguntas GIS nuevas en la evaluación.
- Mapas y salidas para informes.
