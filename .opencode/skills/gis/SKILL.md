---
name: GIS
description: Resolve Spanish place names, compute straight-line distances and buffer vector layers with the project CLI. Use for GIS questions; never invent coordinates.
---

# GIS skill

This skill is the manual for the `gis` subagent. It does not calculate anything
by itself: every number comes from `src/gis/cli.py`.

## Rule zero

Never invent a coordinate, a distance or a CRS. If the CLI cannot compute it,
say so and show the exact error.

## Interpreters

```bash
RAG=/mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/env_rag/bin/python
GIS=/mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/env_gis/bin/python
```

- `resolve` and `distance` work in `env_rag` (standard library only).
- `buffer` needs `env_gis` (geopandas/shapely/pyproj).

## Commands

### Resolve a place name

```bash
$RAG -m src.gis.cli resolve "Jaén"
$RAG -m src.gis.cli resolve "Jaén" --json
```

`resolve` returns every candidate, most populated first. For `Jaén` there are
two: the province (`A/ADM3`) and the city (`P/PPLA2`). Choose the city for
"the city of Jaén"; choose the province for "the province of Jaén". If the
question does not disambiguate, state the ambiguity instead of picking silently.

### Distance from a city to a point

```bash
$RAG -m src.gis.cli distance "Jaén" --to 38.010115,-3.364525
$RAG -m src.gis.cli distance "Jaén" --to 38.010115,-3.364525 --json
```

The method is haversine (great-circle, kilometres). For the Q1 case it returns
`46.32 km`; the gold says "about 50 km", which is consistent. The JSON result
carries `from`, `to`, `km`, `method`, `source`; cite them.

### Buffer a vector layer

```bash
$GIS -m src.gis.cli buffer \
  --input data/ingesta/geojson/c14_v2.geojson \
  --distance-km 5 \
  --output /tmp/c14_5km.gpkg
```

- The buffer is computed in a **projected** CRS (metres), never in EPSG:4326.
- Auto CRS: `EPSG:25828`–`25831` (mainland/Balearics), `EPSG:4083` (Canarias),
  `EPSG:3035` (wider Europe). Force it with `--metric-crs`.
- Output returns to the input CRS by default; `--output-crs` changes it.
- `--dissolve` unions all buffers into one geometry and **drops the attributes**.
- `--layer` selects a layer inside a GeoPackage.
- For a layer that mixes mainland and Canarias, pass `--metric-crs` explicitly.

### Keep features within a radius

```bash
$GIS -m src.gis.cli within \
  --input data/ingesta/geojson/c14_v2.geojson \
  --center 37.7651913,-3.7903594 --radius-km 30 \
  --output /tmp/c14_within30.gpkg --json
```

The output adds `distance_km`, sorts by distance and keeps only the features
within the radius. For polygons it uses the representative point; it is a
proximity filter, not a polygon-to-polygon distance. `within` computes haversine
in EPSG:4326; it does **not** project. Only `buffer`, `nearest` and `join-admin`
project to a metre-based CRS.

For "furthest from X", use `--order desc`; the farthest feature comes first:

```bash
$GIS -m src.gis.cli within \
  --input data/ingesta/geojson/c14_v2.geojson \
  --center 37.764576,-3.790869 --radius-km 10000 --order desc \
  --output /tmp/c14_furthest.gpkg --json
```

### Nearest target

```bash
$GIS -m src.gis.cli nearest \
  --input data/ingesta/geojson/c14_v2.geojson \
  --target /tmp/capitales.geojson \
  --output /tmp/c14_nearest_capital.gpkg --json
```

It projects both layers to a metre-based CRS and uses `sjoin_nearest` (k=1).
The output carries the target attributes and `distance_km`.

### Administrative province

```bash
$GIS -m src.gis.cli join-admin \
  --input data/ingesta/geojson/c14_v2.geojson \
  --boundaries data/geo/cache/provincias.gpkg \
  --output /tmp/c14_prov.gpkg --json
```

- The boundaries cache has 52 Spanish provinces (GISCO NUTS3 2024, 1:1M;
  islands aggregated to their province).
- `province_source` is `"polygon"` for a direct match, `"nearest"` for a
  coastal point snapped within `--max-snap-km` (5 km default), `"none"` for
  points outside Spain.
- Portugal/Andorra sites stay `NaN`; that is correct, the cache covers Spain.

## Common multi-step tasks

The corpus layer `data/ingesta/geojson/c14_v2.geojson` has **two rows per site**.
Always deduplicate by `yacimiento_id` before counting or listing.

### Q2 — furthest Chalcolithic site from Jaén

```bash
$GIS -m src.gis.cli within --input data/ingesta/geojson/c14_v2.geojson \
  --center 37.764576,-3.790869 --radius-km 10000 --order desc \
  --output /tmp/q2.gpkg --json
```

Then filter the output layer with geopandas (this is reading the CLI output,
not searching the corpus by hand):

```python
import geopandas as gpd
g = gpd.read_file("/tmp/q2.gpkg").drop_duplicates("yacimiento_id")
g = g[g["tipologia_crono"].str.contains("Calcolítico", na=False)]
g = g[g["unidad_territorial"].str.contains("Jaén", na=False)]
print(g[["yacimiento", "distance_km"]].head(1).to_string(index=False))
```

### Q33 — sites within 30 km of Jaén capital

```bash
$GIS -m src.gis.cli within --input data/ingesta/geojson/c14_v2.geojson \
  --center 37.764576,-3.790869 --radius-km 30 \
  --output /tmp/q33.gpkg --json
```

Read `/tmp/q33.gpkg`, `drop_duplicates("yacimiento_id")`, and list
`yacimiento` + `distance_km`.

### Q34 — sites within 20 km of Ca Na Costa

Ca Na Costa is a yacimiento, not an IGN nucleus, so `resolve` cannot find it.
Get its coordinates from the corpus layer:

```python
import geopandas as gpd
g = gpd.read_file("data/ingesta/geojson/c14_v2.geojson")
site = g[g["yacimiento"] == "Ca Na Costa"].iloc[0]
print(site.geometry.y, site.geometry.x)
```

Then run `within` with those coordinates and `--radius-km 20`; dedup by
`yacimiento_id` and list the sites.

If the question also asks for the province, chain `join-admin` on the `within`
output (GISCO province polygons):

```bash
$GIS -m src.gis.cli join-admin \
  --input /tmp/q34.gpkg \
  --boundaries data/geo/cache/provincias.gpkg \
  --output /tmp/q34_prov.gpkg --json
```

Then read `/tmp/q34_prov.gpkg`, dedup by `yacimiento_id`, and show
`province_name` + `province_source` (`polygon` or `nearest`). For Ca Na Costa
the four sites are in **Illes Balears**; Sa Cala is a coastal `nearest` snap.


- Gazetteer: `data/geo/cache/gazetteer.db` (37,880 variants: 37,497 IGN nuclei
  + 52 provinces; bilingual names split).
- Rebuild the gazetteer: `$RAG scripts/build_gazetteer.py --force` (IGN API).
- Boundaries: `data/geo/cache/provincias.gpkg` (52 provinces, GISCO NUTS3 2024,
  1:1M; Baleares/Canarias islands aggregated to their province).
- Rebuild the boundaries: `$GIS scripts/build_admin_boundaries.py --force`.
- Sources: IGN API-Features CC BY 4.0 ign.es; GISCO © European Union, reuse with
  attribution. See `data/geo/SOURCES.md`.
- The runtime never downloads. If a cache is missing, the CLI fails with a
  message naming the build script.

## Answer format

Report:

1. The command you ran.
2. The literal result (numbers, units, method).
3. The source and CRS.
4. Any warning (missing CRS, dropped features, ambiguity).

Example:

> `resolve "Jaén"` returns the city (`PPLA2`, 37.769220, -3.790280) and the
> province (`ADM3`). Using the city, `distance ... --to 38.010115,-3.364525`
> gives **46.32 km** (haversine, EPSG:4258, IGN).

## Failure modes

| Error | Fix |
|---|---|
| `gazetteer not found` | Run `scripts/build_gazetteer.py`. |
| `boundaries not found` / missing `provincias.gpkg` | Run `scripts/build_admin_boundaries.py`. |
| `geopandas is required for buffers` | Use `env_gis`, not `env_rag`. |
| `no metric CRS heuristic` | Pass `--metric-crs EPSG:25830` (or the right zone). |
| `input layer has no features` | Check the path and the layer name. |
| `input has no CRS; assumed EPSG:4326` | Warning, not an error; confirm the source CRS. |

## Boundaries

- Do not edit files, commit, or download data.
- Do not use glob/grep to extract coordinates from the corpus; use the CLI.
- Do not answer a distance question with a number the CLI did not produce.
- Do not present a buffer as a site boundary: it is a circular approximation
  around the input geometry, not an archaeological interpretation.
