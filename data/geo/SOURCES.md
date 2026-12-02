# data/geo — fuentes y caché de coordenadas

## `capitales_provincias.csv`

Capitales de provincia (y ciudades uniprovinciales) de España. Alimenta los puntos de
referencia de `superlative_space` (preguntas de distancia) y, más adelante, al subagente
SIG (`odd/tasks/gis-subagent.md`).

- **Origen**: Nomenclátor Geográfico Básico de España (IGN) — tabla subida por el usuario,
  2026-10-15.
- **Transformaciones aplicadas**: separador decimal coma → punto; nombres reparados a mano
  (el pegado original venía con mojibake CP850→CP1252: «Ja‚n»→«Jaén», «M laga»→«Málaga»,
  «A Coru¤a»→«A Coruña»…).
- **Columnas**: `id_ign, entidad, lat_etrs89, lon_etrs89, x_utm_etrs89, y_utm_etrs89`
  (grados decimales; UTM en metros; ETRS89; REGCAN95 en Canarias — irrelevante para
  distancias).
- **Uso**: `GEO_CITY_COORDS_FILE=data/geo/capitales_provincias.csv` (+ `GEO_USE_CITY_COORDS`
  sin poner a `0`) en `src/geo_route.py`. Las filas del fichero sobreescriben las entradas
  con el mismo nombre y añaden las nuevas; la tabla interna queda como respaldo.

## `cache/gazetteer.db`

Base SQLite de topónimos construida desde la **API-Features del IGN**
(`https://api-features.ign.es`), colecciones `nuc` y `administrativeunit`.

- **Origen**: <https://api-features.ign.es>; núcleos de población del NGBE/INE y
  unidades administrativas (provincias).
- **Licencia**: CC BY 4.0 ign.es. Si se publica un trabajo que use estos datos, hay
  que atribuir al IGN.
- **Fecha de la primera construcción**: 2026-10-26.
- **Contenido**: 37.497 núcleos de población + 52 provincias, expandidos a 37.880
  variantes (nombres bilingües como `Alacant/Alicante` se guardan por separado para
  poder buscarlos). `fclass` `P` para núcleos y `A` para provincias. Las filas de
  provincia usan las coordenadas del núcleo capital como punto de referencia, no el
  polígono provincial.
- **CRS**: EPSG:4258 (ETRS89), grados decimales.
- **Columnas**: `id, name, ascii, alts, lat, lon, fclass, fcode, admin1, population,
  norm_name, norm_ascii`.
- **Reconstrucción**: `python scripts/build_gazetteer.py` (IGN por defecto) o
  `python scripts/build_gazetteer.py --force`. La caché está en `.gitignore`; el
  manifiesto (`gazetteer.manifest.json`) y este documento sí se versionan.
- **Fallback**: `python scripts/build_gazetteer.py --source geonames` conserva el
  dump de GeoNames para uso offline o comparación.
- **Uso**: `python -m src.gis.cli resolve "Jaén"` y
  `python -m src.gis.cli distance "Jaén" --to 38.010115,-3.364525`.

### Nota sobre precisión

El núcleo de población del IGN da Jaén en `37.7645763, -3.790869297`; el CSV de
capitales daba `37.7651913, -3.7903594`. La distancia a Eras del Alcázar cambia
**~80 m** (46,32 km vs 46,24 km). Para preguntas con gold «about 50 km» es
irrelevante. La fuente IGN es la autoritativa para nombres y coordenadas oficiales.

## `cache/provincias.gpkg`

Límites provinciales para `geo join-admin`.

- **Origen**: Eurostat GISCO, NUTS 2024, nivel 3, resolución 1:1M
  (`NUTS_RG_01M_2024_4326_LEVL_3.geojson`).
- **Licencia**: Eurostat GISCO, reutilización libre con atribución
  (© Unión Europea). Comprobar la política de reutilización antes de publicar.
- **Transformación**: se filtran las features de España (`CNTR_CODE = ES`) y se
  agregan las islas a su provincia:
  - `ES531`, `ES532`, `ES533` → Illes Balears.
  - `ES704`, `ES705`, `ES708` → Las Palmas.
  - `ES703`, `ES706`, `ES707`, `ES709` → Santa Cruz de Tenerife.
  - `ES630` → Ceuta, `ES640` → Melilla.
- **Resultado**: 52 provincias en EPSG:4258, una fila por provincia, con
  `province_name` y `nuts_ids`.
- **Reconstrucción**: `python scripts/build_admin_boundaries.py --force`.
- **Cobertura**: solo España. Los yacimientos de Portugal, Andorra u otros países
  quedan sin provincia (`NaN`), que es el comportamiento correcto.
- **Ajuste costero**: `join-admin` asigna la provincia más cercana a los puntos
  que caen fuera del polígono dentro de 5 km (`province_source = "nearest"`).

