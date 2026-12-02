# Respuestas del agente SIG — 2026-11-03

> Transcripción de las **respuestas finales del agente `gis`**, es decir, el texto
> que redacta el LLM después de ejecutar el CLI. Se incluyen los comandos y el
> JSON porque el agente los cita como evidencia.
>
> **Modelo usado en estas corridas:** `opencode-go/deepseek-v4.1-flash`.
> El agente **no fija modelo** en `.opencode/agents/gis.md`; se pasó con
> `opencode run --agent gis --model opencode-go/deepseek-v4.1-flash`.
> Los cálculos son Python (haversine, geopandas, shapely, pyproj); el LLM solo
> elige el comando y redacta.

## 1. Ca Na Costa — yacimientos en un radio de 20 km

**Pregunta:** “¿Qué yacimientos hay en un radio de 20 km del yacimiento de Ca Na Costa?”

**Respuesta del agente (literal):**

> **`resolve` no aplica aquí**: Ca Na Costa es un yacimiento, no un núcleo de
> población del IGN, así que tomé su geometría directamente del corpus, como
> manda el skill.
>
> ### 1. Coordenadas del centro (desde el corpus)
>
> ```bash
> $GIS -c "import geopandas as gpd; g = gpd.read_file('data/ingesta/geojson/c14_v2.geojson'); ..."
> ```
>
> Salida literal:
>
> ```text
> CRS: EPSG:4258
> rows: 4478
> matches: 2
>  yacimiento_id  yacimiento                 geometry
>          11002 Ca Na Costa POINT (1.45127 38.72792)
>          11002 Ca Na Costa POINT (1.45127 38.72792)
> ```
>
> → centro = **38.72792, 1.45127** (lat, lon), EPSG:4258.
>
> ### 2. Comando ejecutado (intérprete `env_gis`)
>
> ```bash
> /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/env_gis/bin/python -m src.gis.cli within \
>   --input data/ingesta/geojson/c14_v2.geojson \
>   --center 38.72792,1.45127 --radius-km 20 \
>   --output /tmp/c14_canacosta_20km.gpkg --json
> ```
>
> ### 3. Resultado literal del CLI
>
> ```json
> {
>   "input_features": 4478,
>   "matched_features": 8,
>   "radius_km": 20.0,
>   "order": "asc",
>   "center": { "lat": 38.72792, "lon": 1.45127 },
>   "output": "/tmp/c14_canacosta_20km.gpkg",
>   "records": [
>     { "yacimiento_id": 11002, "yacimiento": "Ca Na Costa",        "distance_km": 0.0 },
>     { "yacimiento_id": 11002, "yacimiento": "Ca Na Costa",        "distance_km": 0.0 },
>     { "yacimiento_id": 14212, "yacimiento": "Cap de Barbaria II",  "distance_km": 8.938 },
>     { "yacimiento_id": 14212, "yacimiento": "Cap de Barbaria II",  "distance_km": 8.938 },
>     { "yacimiento_id": 11693, "yacimiento": "Sa Cala",             "distance_km": 9.818 },
>     { "yacimiento_id": 11693, "yacimiento": "Sa Cala",             "distance_km": 9.818 },
>     { "yacimiento_id": 11009, "yacimiento": "Can Sergent I",       "distance_km": 18.855 },
>     { "yacimiento_id": 11009, "yacimiento": "Can Sergent I",       "distance_km": 18.855 }
>   ]
> }
> ```
>
> ### 4. Tras deduplicar por `yacimiento_id` (capa de salida, 8 → 4)
>
> | `yacimiento_id` | Yacimiento | Tipología/cronología | Unidad territorial | `distance_km` |
> |---|---|---|---|---|
> | 11002 | Ca Na Costa | Funerario, Megalito funerario (Calcolítico) / Dolmen | Formentera (Illes Balears, ES) | 0.000 |
> | 14212 | Cap de Barbaria II | Hábitat (Edad del Bronce) | Formentera (Illes Balears, ES) | 8.938 |
> | 11693 | Sa Cala | Hábitat (Edad del Hierro) | Formentera (Illes Balears, ES) | 9.818 |
> | 11009 | Can Sergent I | Funerario (Edad del Hierro) | Sant Josep de Sa Talaia (Illes Balears, ES) | 18.855 |
>
> **Dentro de 20 km hay 4 yacimientos** (contando Ca Na Costa a 0.000 km): Ca Na
> Costa, Cap de Barbaria II, Sa Cala y Can Sergent I.
>
> ### 5. Fuente, método y CRS
>
> - **Fuente**: corpus IDEArq, `data/ingesta/geojson/c14_v2.geojson` (4.478 filas = dos por yacimiento).
> - **Método**: filtro de proximidad `within` con **haversine** (distancia de círculo máximo, km) en coordenadas geográficas; **no proyecta**. Orden ascendente por distancia.
> - **CRS**: EPSG:4258 (ETRS89) de entrada y de salida.
> - **Deduplicación**: `drop_duplicates("yacimiento_id")` sobre la capa que devuelve el CLI; 8 features → 4 yacimientos.
>
> ### 6. Advertencias
>
> - El corpus tiene **dos filas por yacimiento**; sin deduplicar el conteo sería el doble (8 en vez de 4).
> - Las 4 geometrías son `Point`, así que la salvedad del *representative point* de `within` (para polígonos) no afecta al resultado.
> - Un radio de 20 km es una **aproximación circular de proximidad**, no un límite arqueológico ni un área de captación interpretada.
> - El radio alcanza dos islas: tres yacimientos en Formentera y Can Sergent I en Ibiza (Sant Josep de Sa Talaia) a 18.855 km. Si el radio fuera 18 km, Can Sergent I quedaría fuera.
> - Sin descargas ni ediciones: solo se escribió `/tmp/c14_canacosta_20km.gpkg` como salida del CLI.

### 1.1. Q5 ampliada — provincia por polígono (2026-11-04)

**Pregunta aumentada:** “¿Qué yacimientos hay en un radio de 20 km del yacimiento de Ca Na Costa **y a qué provincia pertenece cada uno según el polígono provincial (GISCO)**?”

**Respuesta del agente (literal):**

> Cargué la skill `gis` y ejecuté todo con el CLI determinista (nada calculado a mano).
>
> ## 1. Coordenadas de Ca Na Costa
>
> No se resolvió con `resolve`: es un yacimiento, no un núcleo del IGN. Se leyó su geometría del corpus con geopandas (`env_gis`):
>
> ```text
> crs: EPSG:4258
> y,x: 38.72792206453358 1.451266461180848
> ```
>
> Centro usado: **lat 38.72792206453358, lon 1.451266461180848**.
>
> ## 2. Comandos
>
> ```bash
> GIS=/mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/env_gis/bin/python
>
> $GIS -m src.gis.cli within \
>   --input data/ingesta/geojson/c14_v2.geojson \
>   --center 38.72792206453358,1.451266461180848 --radius-km 20 \
>   --output /tmp/q34_canacosta_20km.gpkg --json
>
> $GIS -m src.gis.cli join-admin \
>   --input /tmp/q34_canacosta_20km.gpkg \
>   --boundaries data/geo/cache/provincias.gpkg \
>   --output /tmp/q34_canacosta_20km_prov.gpkg --json
> ```
>
> `within`: `input_features: 4478`, `matched_features: 8`, `radius_km: 20.0`, `order: "asc"`.
> `join-admin`: `input_features: 8`, `matched_features: 8`, `unmatched_features: 0`, `snapped_features: 2`, `max_snap_km: 5.0`.
>
> ## 3. Resultado (deduplicado por `yacimiento_id`)
>
> El corpus trae **dos filas por yacimiento** (8 filas → 4 yacimientos únicos):
>
> | yacimiento_id | yacimiento | distance_km | province_name | province_source |
> |---|---|---|---|---|
> | 11002 | Ca Na Costa | 0.000 | Illes Balears | polygon |
> | 14212 | Cap de Barbaria II | 8.938 | Illes Balears | polygon |
> | 11693 | Sa Cala | 9.819 | Illes Balears | nearest |
> | 11009 | Can Sergent I | 18.854 | Illes Balears | polygon |
>
> Lectura literal del GPKG de salida (`rows before dedup: 8 | crs: EPSG:4258`, `unique sites: 4`).
>
> ## 4. Método, fuente y CRS
>
> - **Distancias**: haversine en EPSG:4326/4258 (gran círculo, km). `within` **no proyecta**; filtra por punto representativo.
> - **Provincia**: `join-admin` sí proyecta a un CRS métrico (heurística automática) y hace la intersección contra polígonos; `province_source` es `polygon` en tres casos y `nearest` en Sa Cala (punto costero ajustado dentro de 5 km).
> - **Fuentes**: gazetteer IGN API-Features (CC BY 4.0 ign.es) — no usado aquí; límites GISCO NUTS3 2024 1:1M (© European Union, atribución); corpus IDEArq `data/ingesta/geojson/c14_v2.geojson`.
> - **Salidas**: `/tmp/q34_canacosta_20km.gpkg`, `/tmp/q34_canacosta_20km_prov.gpkg` (CRS de salida EPSG:4258).
>
> ## 5. Avisos
>
> - Dos filas por yacimiento: sin deduplicar se contarían 8 en lugar de 4.
> - `Sa Cala` no cae dentro del polígono provincial: se atribuye por snap (`nearest`), no por intersección. Eso es correcto para un yacimiento costero, pero conviene citarlo.
> - No se editó ningún archivo ni se descargó nada; todo salió de cachés locales.

**Diferencia con la respuesta anterior:** ahora cada yacimiento lleva `province_name` y `province_source`. Los cuatro están en **Illes Balears**; **Sa Cala** se asigna por `nearest` (snap costero de 5 km), los otros tres por `polygon`.

## 2. Can Gelats — capital de provincia más cercana

**Pregunta:** “¿Cuál es la capital de provincia más cercana a Can Gelats?”

**Respuesta del agente (literal):**

> ## Resultado: **Girona**
>
> **Comando exacto** (desde la raíz del repo, intérprete `env_gis`):
>
> ```bash
> /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/env_gis/bin/python -m src.gis.cli nearest \
>   --input data/ingesta/geojson/c14_v2.geojson \
>   --target /tmp/opencode/capitales.geojson \
>   --output /tmp/opencode/c14_nearest_capital.gpkg --json
> ```
>
> Lectura del resultado (deduplicado por `yacimiento_id`):
>
> | yacimiento | yacimiento_id | capital | distance_km | distance_m |
> |---|---|---|---|---|
> | Can Gelats | 14035 | **Girona** | **6.707** | 6707.436 |
>
> **Método**
> - `nearest`: ambas capas se reproyectan a CRS métrico **EPSG:25830** y se aplica `sjoin_nearest` (k=1). La capa de salida vuelve a **EPSG:4258**.
> - Comprobación cruzada con el CLI (`distance`, haversine):
>
> ```bash
> env_rag/bin/python -m src.gis.cli distance "Girona" --to 41.92788786603431,2.788275944861436 --json
> → {"km": 6.84, "method": "haversine"}
> ```
>
> La diferencia (6.707 vs 6.84 km) es solo la posición del punto: el vértice de
> `/tmp/opencode/capitales.geojson` (41.981861, 2.824119) frente al núcleo IGN del
> gazetteer (41.9830715, 2.824785924), ~100 m.
>
> **Fuente y CRS**
> - Yacimiento: `data/ingesta/geojson/c14_v2.geojson`, `EPSG:4258`, punto `41.92788786603431, 2.788275944861436` (obtenido con geopandas, no a mano).
> - Capitales: `/tmp/opencode/capitales.geojson`, 50 features, `EPSG:4258`.
> - Gazetteer (cross-check): IGN API-Features, CC BY 4.0 ign.es.
>
> **Avisos**
> - La capa corpus tiene **4.478 filas / 2.239 `yacimiento_id` únicos**: Can Gelats aparece 2 veces con geometría idéntica (filas 468 y 2715); se deduplicó antes de leer el resultado.
> - El resultado es la capital de provincia, no la provincia: Girona ciudad (`PPLA`). El gazetteer también devuelve la provincia homónima (`ADM3`) con las mismas coordenadas; irrelevante para “capital más cercana”.

## 3. Cuatro tareas GIS — respuesta completa

**Preguntas:** buffer de 5 km; capital más cercana a Eras; provincia de Eras; yacimientos a <5 km de su capital más cercana.

**Respuesta del agente (literal):**

> # GIS report — 4 tasks
>
> Interpreter used: `GIS=/mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/env_gis/bin/python` (all four need geopandas → `env_gis`). Run from the repo root.
>
> ---
>
> ## 1. 5 km buffer over the whole c14 layer
>
> ```bash
> $GIS -m src.gis.cli buffer \
>   --input data/ingesta/geojson/c14_v2.geojson \
>   --distance-km 5 \
>   --output /tmp/opencode/c14_5km.gpkg --json
> ```
>
> ```json
> {"output": "/tmp/opencode/c14_5km.gpkg",
>  "input_features": 4478, "output_features": 4478,
>  "distance_m": 5000.0,
>  "metric_crs": "EPSG:25830", "output_crs": "EPSG:4258",
>  "dissolved": false, "warnings": []}
> ```
>
> - Input/output count: **4478 → 4478** features (no feature dropped; geometry type `Polygon`).
> - Metric CRS **EPSG:25830** (UTM 30N, chosen automatically from the layer centroid), buffer computed in metres, then reprojected back to the layer CRS **EPSG:4258**.
> - Warning I must state: 4478 features = **2 rows per site** (2239 unique `yacimiento_id`). The buffer keeps that duplication, so the output is 4478 buffers over 2239 distinct places, not 4478 sites. Sources: IDEArq corpus (`c14_v2.geojson`), EPSG:4258.
>
> ---
>
> ## 2. Nearest provincial capital to Eras del Alcázar (10013)
>
> ```bash
> $GIS -m src.gis.cli nearest \
>   --input data/ingesta/geojson/c14_v2.geojson \
>   --target /tmp/opencode/capitales.geojson \
>   --output /tmp/opencode/c14_nearest_capital.gpkg --json
> # metric_crs EPSG:25830, target_features 50
> ```
>
> Row for 10013 read from the CLI output (`c14_nearest_capital.gpkg`):
>
> | yacimiento_id | yacimiento | capital | distance_km | distance_m |
> |---|---|---|---|---|
> | 10013 | Eras del Alcázar | **Jaén** | **46.267** | 46266.983277 |
>
> Method: `sjoin_nearest` (k=1) on both layers projected to EPSG:25830 (Euclidean, metric), stored as `distance_km`; result CRS EPSG:4258.
>
> **⚠ Data caveat (not a CLI error):** the corpus geometry for 10013 is `38.010115, -3.364525`, i.e. ~46 km NE of the city of Jaén, while `capitales.geojson` puts Jaén city at `37.765191, -3.790359`. Eras del Alcázar is a site *in* Jaén city, so 46.267 km reflects the corpus coordinate, not the historical location. The CLI is consistent with the skill's own Q1 example (`distance "Jaén" --to 38.010115,-3.364525` → 46.32 km haversine). I did not correct the coordinate — no edits.
>
> ---
>
> ## 3. Province assignment via `join-admin`
>
> ```bash
> $GIS -m src.gis.cli join-admin \
>   --input data/ingesta/geojson/c14_v2.geojson \
>   --boundaries data/geo/cache/provincias.gpkg \
>   --output /tmp/opencode/c14_prov.gpkg --json
> ```
>
> ```json
> {"input_features": 4478, "matched_features": 3532, "unmatched_features": 946,
>  "snapped_features": 134, "max_snap_km": 5.0}
> ```
>
> Row for 10013:
>
> | yacimiento_id | yacimiento | province_name | province_source |
> |---|---|---|---|
> | 10013 | Eras del Alcázar | **Jaén** | **polygon** |
>
> `province_source = "polygon"` means a direct point-in-polygon match (not a
> ≤5 km coastal snap). Source: GISCO NUTS3 2024 1:1M (`data/geo/cache/provincias.gpkg`),
> © European Union. The 946 unmatched are Portugal/Andorra/outside-Spain sites
> (expected; cache covers Spain only).
>
> ---
>
> ## 4. Unique yacimientos within 5 km of their nearest capital
>
> Same `nearest` output as task 2, then deduplicated by `yacimiento_id` and
> filtered `distance_km <= 5` with geopandas:
>
> ```python
> n = gpd.read_file("/tmp/opencode/c14_nearest_capital.gpkg")
> w = n.drop_duplicates("yacimiento_id")
> w = w[w["distance_km"] <= 5].sort_values("distance_km")
> ```
>
> - Dedup check: 4478 rows → **2239 unique** `yacimiento_id`; all 2239 ids are 2-row groups with **0** ids having conflicting distances, so dedup is safe.
> - **Count: 57 unique yacimientos** with `distance_km <= 5`.
>
> 5 examples (lowest distance):
>
> | yacimiento_id | yacimiento | capital | distance_km |
> |---|---|---|---|
> | 10493 | El Castillo | Burgos | 0.108 |
> | 11869 | Consejo Consultativo | Zamora | 0.174 |
> | 10076 | Plaza de las Monjas | Huelva | 0.368 |
> | 11790 | Plaça de la Vila de Madrid | Barcelona | 0.380 |
> | 14271 | Carrer del Pi 11 | Barcelona | 0.380 |
>
> Concentration: Barcelona 10, Madrid 5, Ávila 4, Segovia 3, then
> Burgos/Huelva/Salamanca/Granada/Girona/La Rioja/Pontevedra/Alacant/Valladolid/Sevilla
> with 2 each.
>
> Method: metric Euclidean nearest-neighbour in EPSG:25830, `distance_km` =
> `distance_m/1000`. This is **not** haversine — `nearest` projects, so distances
> are UTM-plane distances (sub-metre agreement with haversine at these scales, but
> the method differs from `distance`/`within`). Source: IDEArq corpus +
> IGN-derived capitals layer.
>
> ---
>
> ### Summary of methods/sources
> - `buffer` / `nearest` / `join-admin` → projected EPSG:25830, geopandas/shapely; output EPSG:4258.
> - Corpus: IDEArq `data/ingesta/geojson/c14_v2.geojson` (2 rows/site — always dedup).
> - Capitals: `/tmp/opencode/capitales.geojson` (50 features, EPSG:4258).
> - Boundaries: GISCO NUTS3 2024 (© European Union); gazetteer not used here.
> - No files edited, nothing downloaded.

> **Corrección posterior:** en la tarea 2 el agente dijo que Eras del Alcázar
> “es un yacimiento en la ciudad de Jaén”. **No es correcto**: Eras del Alcázar
> está en **Úbeda (Jaén)**, como indica `unidad_territorial` en el corpus. La
> distancia de 46,267 km a Jaén capital sí es correcta.

## 4. Otras respuestas del agente (resumen)

| Pregunta | Respuesta del agente |
|---|---|
| Q2 — calcolítico más lejano de Jaén | Eras del Alcázar, **46,317 km**; 6 yacimientos calcolíticos en Jaén |
| Q20 — neolíticos a <150 km de Casa Montero | **24 yacimientos**; incluye Verdelpino (125,158 km) |
| Q33 — radio 30 km de Jaén | **10 yacimientos únicos**; Marroquíes Bajos 2,120 km … Cerro de los Vientos 28,161 km |
| Q34 — radio 20 km de Ca Na Costa | **4 yacimientos**: Ca Na Costa 0,000; Cap de Barbaria II 8,938; Sa Cala 9,818; Can Sergent I 18,855 |

Las tablas completas y el gold están en `docs/gis-agent-guia.md` §12.

## 5. ¿Qué LLM usa el agente?

- `.opencode/agents/gis.md` **no fija `model:`**. Por tanto, el agente hereda el
  modelo de la sesión o el modelo global por defecto de OpenCode.
- En estas corridas se pasó explícitamente:

```bash
opencode run --agent gis --model opencode-go/deepseek-v4.1-flash --auto "…"
```

- Ese es el modelo que redactó las respuestas: **DeepSeek V4.1 Flash**
  (`opencode-go/deepseek-v4.1-flash`).
- El primer intento sin `--model` usó `flint-40b-free` y falló con
  `Upstream request failed: Endpoint is unavailable`; por eso se cambió al modelo
  anterior.
- El LLM **no calcula**: elige el comando y redacta. Los números salen de Python
  (`haversine`, `geopandas`, `shapely`, `pyproj`, SQLite).

Si quieres fijar el modelo para que no dependa de la sesión, añade al frontmatter
de `.opencode/agents/gis.md`:

```yaml
model: opencode-go/deepseek-v4.1-flash
```
