# Guía subagente SIG (RAG-IDEArq)

**Análisis detallado (30-oct / 3-nov-2026):**
[`docs/gis-agent-analisis-2026-11-03.md`](gis-agent-analisis-2026-11-03.md) —
comparativas Route B vs agente, Q7/Q11/Q14/Q15, Ca Na Costa, haversine/pyproj y
CRS 25830/25831.

**Respuestas del agente (texto redactado por el LLM):**
[`docs/gis-agent-respuestas-2026-11-03.md`](gis-agent-respuestas-2026-11-03.md).

## 1. El problema, en una frase

Antes, para responder “¿qué yacimiento está más lejos de Jaén?” había que subir a mano
una tabla de coordenadas. Ahora hay una **despensa** de coordenadas descargada de una
fuente pública, una **calculadora** GIS y un **cocinero** (el agente) que entiende la
pregunta y llama a la calculadora.

## 2. Las cuatro piezas

| Pieza | Nombre técnico | Qué hace | ¿Es un agente? |
|---|---|---|---|
| La despensa | `data/geo/cache/gazetteer.db` y `provincias.gpkg` | guarda coordenadas y límites | no |
| La calculadora | `src/gis/cli.py` | resuelve nombres, calcula distancias, radios, buffers, vecinos y provincias | no |
| El cocinero | `.opencode/agents/gis.md` | entiende la pregunta y llama a la calculadora | **sí** |
| La receta | `.opencode/skills/gis/SKILL.md` | manual que le dice al agente qué comando usar | no |

La diferencia importante: **el agente no calcula**. Solo decide qué comando ejecutar,
lee el resultado y lo explica. La geometría la hace la calculadora.

## 3. Flujo de una pregunta

Pregunta: “¿cuántos yacimientos hay a menos de 30 km de Jaén?”

```text
Tú preguntas
   │
   ▼
Agente (lee la skill)
   │  resolve "Jaén"          -> ciudad vs provincia
   │  within --radius-km 30   -> lista de yacimientos
   ▼
Calculadora (CLI)
   │
   ▼
Caché local (gazetteer.db, provincias.gpkg)
   │
   ▼
Agente responde: “10 yacimientos, método haversine, fuente IDEArq/IGN”
```

## 4. Los comandos, uno a uno

### `resolve` — “¿dónde está este nombre?”

```bash
python -m src.gis.cli resolve "Jaén"
```

Devuelve candidatos:

```text
Jaén   A/ADM3   ...   (provincia)
Jaén   P/PPLA2  ...   (ciudad)
```

Por eso el agente puede distinguir “la ciudad de Jaén” de “la provincia de Jaén”.

### `distance` — “¿a cuántos km está?”

```bash
python -m src.gis.cli distance "Jaén" --to 38.010115,-3.364525
```

Devuelve kilómetros en línea recta (haversine). Para Q1 da **46,32 km**.

### `buffer` — “dibuja un área de X km alrededor”

```bash
python -m src.gis.cli buffer --input sitios.geojson --distance-km 5 --output sitios_5km.gpkg
```

Necesita `env_gis` (geopandas). El buffer se calcula en metros, nunca en grados.

### `within` — “¿qué hay dentro de este radio?”

```bash
python -m src.gis.cli within --input sitios.geojson \
  --center 37.7651913,-3.7903594 --radius-km 30 --output dentro30.gpkg
```

Añade `distance_km` y ordena por distancia. Sobre `c14_v2.geojson` devuelve
**20 filas = 10 yacimientos únicos** (el fichero tiene dos filas por sitio).

### `nearest` — “¿cuál es el más cercano?”

```bash
python -m src.gis.cli nearest --input sitios.geojson --target capitales.geojson
```

Añade el target más cercano y `distance_km`. Es k=1.

### `join-admin` — “¿a qué provincia pertenece?”

```bash
python -m src.gis.cli join-admin --input sitios.geojson \
  --boundaries data/geo/cache/provincias.gpkg --output sitios_prov.gpkg
```

Añade `province_name` y `province_source`:

- `polygon`: el punto cae dentro de la provincia.
- `nearest`: cae en la costa y se ajusta a la provincia más cercana (5 km).
- `none`: está fuera de España (Portugal, Andorra…).

## 5. De dónde salen los datos

### Gazeteer (ciudades y provincias)

```text
API-Features del IGN
https://api-features.ign.es
  ├── nuc: 37.497 núcleos de población
  └── administrativeunit: 52 provincias
        │
        ▼
scripts/build_gazetteer.py
        │
        ▼
data/geo/cache/gazetteer.db   (SQLite, 37.880 variantes)
```

No se descarga una base ya hecha: se consulta la API del IGN y se construye la caché.
La base es una **foto fija**, no un servicio vivo.

### Límites provinciales

```text
Eurostat GISCO NUTS3 2024, 1:1M   (27,6 MB)
        │
        ▼
scripts/build_admin_boundaries.py
        │
        ▼
data/geo/cache/provincias.gpkg   (52 provincias, EPSG:4258)
```

Las islas de Baleares y Canarias se agregan a su provincia. Los límites siguen
saliendo de GISCO; la API del IGN también los tiene (`administrativeunit`) y se
puede cambiar más adelante.

### Coordenadas de los yacimientos

No salen del gazetteer: salen del corpus IDEArq
(`data/ingesta/geojson/c14_v2.geojson`). El gazetteer es para ciudades y provincias.

## 6. Por qué ahora la fuente es el IGN

- **IGN API-Features** es la fuente oficial: nombres en español (y bilingües), población
  del INE, código de provincia y coordenadas ETRS89.
- La colección `nuc` trae **37.497 núcleos de población**; `administrativeunit` trae las
  **52 provincias**. El script los descarga, los convierte a SQLite y añade una fila por
  variante bilingüe (`Alacant` y `Alicante`, por ejemplo).
- **GeoNames** queda solo como plan B (`--source geonames`): útil si no hay red o para
  comparar. Ya no es la fuente por defecto.
- **GISCO** se mantiene para los límites provinciales porque es un fichero completo y
  versionado; la API del IGN también los expone y se puede migrar después.

Diferencia en Jaén: el núcleo del IGN da `37.7645763, -3.790869297`; el CSV de capitales
daba `37.7651913, -3.7903594`. La distancia a Eras del Alcázar cambia **~80 m**
(46,32 vs 46,24 km). Para “about 50 km” es irrelevante.

## 7. ¿Tener la base es lo mismo que subir un CSV?

En el fondo, **las dos son tablas de nombres y coordenadas**. La diferencia está en
cómo se fabrican y se consultan:

| CSV manual | Base de datos |
|---|---|
| Lo preparas tú | Lo genera un script desde la API del IGN |
| 50 filas | 37.880 variantes de 37.497 núcleos + 52 provincias |
| Una coordenada por nombre | Ciudad/provincia, población, provincia, nombres bilingües |
| Búsqueda recorriendo filas | Búsqueda indexada (SQLite) |
| Si falta un nombre, lo añades a mano | Se reconstruye con `--force` |
| No distingue “Jaén ciudad” de “Jaén provincia” | Devuelve candidatos y el agente elige |

Pero **no es magia**: la base es un snapshot. No se actualiza sola. Si mañana quieres
IGN, cambias el script que la construye; el agente y los comandos no cambian.

El CSV no se tira: sigue como respaldo y para la comparación (`GEO_USE_GAZETTEER=0`).

### ¿Qué hace geopandas por dentro?

| Cálculo | Función | Qué hace |
|---|---|---|
| Distancia punto a punto | `haversine_km` (**no** es geopandas) | fórmula esférica en Python |
| Reproyectar | `GeoDataFrame.to_crs` | cambia de EPSG usando `pyproj` |
| Buffer | `GeoSeries.buffer` | polígono a X metros en un CRS proyectado (Shapely/GEOS) |
| Punto representativo | `geometry.representative_point` | punto dentro de un polígono |
| Unir geometrías | `geometry.union_all` | una sola geometría |
| Área | `geometry.area` | área en unidades del CRS |
| Punto en polígono | `geopandas.sjoin(..., predicate="intersects")` | cruza puntos y polígonos |
| Vecino más cercano | `geopandas.sjoin_nearest(..., distance_col=...)` | target más cercano y distancia |
| Disolver | `GeoDataFrame.dissolve` | agrupa y une por provincia |
| Leer/escribir | `geopandas.read_file` / `to_file` | GeoJSON, GeoPackage, etc. |

Geopandas no calcula las distancias Haversine: eso es Python puro. Geopandas se usa
para leer capas, reproyectar, hacer buffers, cruces espaciales y joins de vecino más
cercano. Por debajo, `pyproj` transforma coordenadas y Shapely/GEOS hace la geometría.

## 8. Qué puede y qué no puede hacer el agente

**Puede:**

- Resolver un nombre y distinguir ciudad/provincia.
- Calcular distancias en línea recta.
- Filtrar por radio, hacer buffers, buscar el más cercano.
- Asignar provincia por punto en polígono.
- Decir la fuente, el método y el CRS.

**No puede:**

- Inventar coordenadas.
- Descargar datos en tiempo de ejecución.
- Editar ficheros ni hacer commits.
- Decidir si un yacimiento es de una cultura o período.
- Sustituir a un SIG profesional para límites finos o catastro.

**Avisos importantes:**

- La distancia es en línea recta, no por carretera.
- La ciudad es un punto; no es el polígono del municipio.
- En la costa, el punto puede caer fuera del polígono y se ajusta 5 km.
- Portugal y Andorra no tienen provincia española (`none`).

## 9. Cómo se usa

El agente vive en `.opencode/` del repositorio. Para que OpenCode lo descubra, hay que
arrancar desde el repositorio:

```bash
cd /mnt/netapp1/Store_CSIC/home/csic/usi/eag/idearq-rag
opencode
```

O en modo no interactivo:

```bash
opencode run --agent gis --model opencode-go/deepseek-v4.1-flash --auto \
  "¿Cuántos yacimientos hay a menos de 30 km de Jaén?"
```

Para geometría, el agente usa `env_gis`. Para `resolve` y `distance`, `env_rag`.

## 10. Estado actual y límites

- **Opción 1** (gazetteer en `geo_route`): evaluada con Q1/Q33/Q34, **3/3 con CSV y
  3/3 con gazetteer**. El flag `GEO_USE_GAZETTEER` está **apagado** por defecto; falta
  repetir la evaluación con las 34 preguntas antes de activarlo.
- **Opción 2** (`within`, `nearest`, `join-admin`): implementada y probada.
- **Tests**: 6/6 gazetteer, 8/8 geometría, 43/43 ruta.
- **Pendiente**: municipios/comunidades, evaluación completa, mapas, refinamiento IGN
  y comando de cronología (`geo periods`, `geo dates`), aparcado como T8.

## 11. Para contarlo en un minuto

> “Antes dependíamos de una tabla de coordenadas hecha a mano. Ahora hay una caché
> descargada del IGN, una calculadora GIS y un agente que llama a la calculadora.
> El agente no inventa coordenadas: pide, calcula y cita la fuente. Tiene comandos para
> resolver nombres, distancias, radios, buffers, vecinos y provincia. La caché no se
> actualiza sola: se reconstruye con un script. No es lo mismo que un CSV: es una tabla
> más grande, generada, indexada y versionada, pero sigue siendo un snapshot.”

## 12. Preguntas geo resueltas por el agente (2026-10-26)

> Esta sección es para comparar: **pregunta**, **respuesta del agente** y **gold oficial**.
> Las respuestas del agente son de una corrida real con el gazetteer del IGN.
> El gold está copiado literalmente de `data/eval_questions.py` / `data/eval_gold_labels.py`.
>
> **Nota de numeración:** Q2 es la pregunta de Jaén en `data/eval_questions.py`
> (la primera pregunta geo); en el backlog antiguo se la llamó Q1.
>
> **Corrida:** 2026-10-26, agente `gis`, modelo `deepseek-v4.1-flash`, gazetteer IGN.

### Q2 — yacimiento calcolítico más lejano de la ciudad de Jaén

**Pregunta:**

> Which Chalcolithic site is the furthest from the city of Jaén, in the province of Jaén?

**Respuesta del agente:**

> **Eras del Alcázar** (Úbeda, Jaén), **46,317 km**.
> De los 6 yacimientos calcolíticos de la provincia de Jaén, es el más lejano.

**Gold (`data/eval_questions.py`, Q2):**

> The Eras del Alcázar site, situated about 50 km from the city of Jaén.

**Gold corto (`data/eval_gold_labels.py`, Q2):** `Eras del Alcázar`.

**Nota del gold (`data/eval_gold_labels.py`, Q2):** “Superlative by distance: needs the full Jaen+Chalcolithic candidate set with coordinates, not top-k similarity.” `verified: None`.

**Comparación:** coincide el yacimiento y el orden. La distancia calculada (46,317 km) es compatible con el gold (“about 50 km”).

**Comando del agente:**

```bash
env_gis/bin/python -m src.gis.cli within \
  --input data/ingesta/geojson/c14_v2.geojson \
  --center 37.764576,-3.790869 --radius-km 10000 --order desc \
  --output /tmp/q2.gpkg --json
# después: dedup por yacimiento_id, filtrar Calcolítico + Jaén, coger la primera fila
```

### Q20 — yacimientos neolíticos a menos de 150 km de Casa Montero

**Pregunta:**

> Yacimientos neolíticos situados a menos de 150 km de Casa Montero.

**Respuesta del agente:** **24 yacimientos únicos**.

| Yacimiento | km |
|---|---:|
| Casa Montero | 0,000 |
| El Cañaveral | 2,994 |
| Capanegra/Deseada | 6,093 |
| El Congosto | 9,234 |
| O'Donnell | 11,022 |
| Pista de Motos | 13,025 |
| Colector H05 | 13,398 |
| La Paleta | 45,462 |
| Cueva de la Ventana | 49,094 |
| Cueva de la Higuera | 50,125 |
| La Ocañuela | 50,179 |
| El Tonto | 61,888 |
| El Castillejo | 73,361 |
| Cueva de la Vaquera | 87,876 |
| La Atalaya | 112,062 |
| Portillo de las Cortes | 119,113 |
| Peña de la Abuela | 119,485 |
| La Lámpara | 119,485 |
| Túmulo de la Sima | 120,195 |
| Carlos Álvarez | 120,225 |
| La Revilla del Campo | 120,887 |
| La Tarayuela | 120,898 |
| **Verdelpino** | **125,158** |
| La Mina | 125,401 |

**Gold (`data/eval_questions.py`, Q20):**

```text
Los yacimientos neolíticos situados a menos de 150 km de Casa Montero son los siguientes:
- La Atalaya, situado en la provincia de Ávila (Muñopepe). Coordenadas: longitud -4,817, latitud 40,636.
- Portillo de las Cortes, situado en la provincia de Guadalajara (Anguita). Coordenadas: longitud -2,407, latitud 41,056.
- El Cañaveral, situado en la provincia de Madrid (Madrid). Coordenadas: longitud -3,56, latitud 40,407.
- Pista de Motos, situado en la provincia de Madrid (Madrid). Coordenadas: longitud -3,665, latitud 40,339.
- O'Donnell, situado en la provincia de Madrid (Madrid). Coordenadas: longitud -3,658, latitud 0,419.
- Casa Montero, situado en la provincia de Madrid (Madrid). Coordenadas: longitud -3,5257, latitud 40,4049.
- Colector H05, situado en la provincia de Madrid (Madrid). Coordenadas: longitud -3,671, latitud 40,351.
- Cueva de la Higuera, situado en la provincia de Madrid (Patones). Coordenadas: longitud -3,509, latitud 40,854.
- Capanegra/Deseada, situado en la provincia de Madrid (Rivas-Vaciamadrid). Coordenadas: longitud -3,52, latitud 40,355.
- El Congosto, situado en la provincia de Madrid (Rivas-Vaciamadrid). Coordenadas: longitud -3,556, latitud 40,329.
- Cueva de la Ventana, situado en la provincia de Madrid (Torrelaguna). Coordenadas: longitud -3,527, latitud 40,851.
- Cueva de la Vaquera, situado en la provincia de Segovia (Torreiglesias). Coordenadas: longitud -4,059, latitud 41,086.
- La Mina, situado en la provincia de Soria (Alcubilla de las Peñas). Coordenadas: longitud -2,55, latitud 41,25.
- Túmulo de la Sima, situado en la provincia de Soria (Miño de Medinaceli). Coordenadas: longitud -2,54, latitud 41,177.
- Peña de la Abuela, situado en la provincia de Soria (Miño de Medinaceli). Coordenadas: longitud -2,514, latitud 41,157.
- La Tarayuela, situado en la provincia de Soria (Miño de Medinaceli). Coordenadas: longitud -2,503, latitud 41,167.
- La Revilla del Campo, situado en la provincia de Soria (Miño de Medinaceli). Coordenadas: longitud -2,515, latitud 41,17.
- Carlos Álvarez, situado en la provincia de Soria (Miño de Medinaceli). Coordenadas: longitud -2,546, latitud 41,187.
- La Lámpara, situado en la provincia de Soria (Miño de Medinaceli). Coordenadas: longitud -2,515, latitud 41,156.
- El Castillejo, situado en la provincia de Toledo (Huecas). Coordenadas: longitud -4,2092, latitud 39,9914.
- El Tonto, situado en la provincia de Toledo (Mocejón). Coordenadas: longitud -3,931, latitud 39,944.
- La Paleta, situado en la provincia de Toledo (Numancia de la Sagra). Coordenadas: longitud -3,864, latitud 40,085.
- La Ocañuela, situado en la provincia de Toledo (Ocaña). Coordenadas: longitud -3,56196, latitud 39.95578
```

**Nota del gold (`data/eval_gold_labels.py`, Q20):** “Deterministic derivation: haversine distance from Casa Montero (GeoJSON id 10681) <= 150 km and tipologia_crono contains Neolitico -> 24 unique yacimientos (48 feature rows: the GeoJSON stores every row twice). The GT lists 23 of them; the extra one is Verdelpino (Cuenca, 125.2 km). Approved 2026-10-20: gold deduped to one c14_v2.geojson; the label accepts the 24-site derivation (including Verdelpino) and is kept as a route test (the filter computes the same list; file-level match only).”

**Comparación:** el agente devuelve **24**; el texto del gold lista **23**. La diferencia es **Verdelpino** (125,158 km), un yacimiento multiperiodo cuyo `tipologia_crono` contiene `Neolítico` además de Paleolítico y Epipaleolítico/Mesolítico. La regla aprobada (substring `Neolítico`) lo incluye; el gold de 23 parece leer solo la fase principal. **No es un fallo de radio**: Verdelpino está a 125 km, muy dentro de los 150 km.

**Comando del agente:**

```bash
# Casa Montero: GeoJSON id 10681, 40.40639792506185, -3.530336999520621
env_gis/bin/python -m src.gis.cli within \
  --input data/ingesta/geojson/c14_v2.geojson \
  --center 40.40639792506185,-3.530336999520621 --radius-km 150 \
  --output /tmp/q20.gpkg --json
# después: dedup por yacimiento_id, filtrar tipologia_crono contains 'Neolítico'
```

### Q33 — yacimientos a menos de 30 km de la capital de Jaén

**Pregunta:**

> Yacimientos en un radio de 30 km de la capital de Jaén.

**Respuesta del agente:** **10 yacimientos únicos**.

| Yacimiento | km |
|---|---:|
| Marroquíes Bajos | 2,120 |
| Cerro de la Horca | 5,737 |
| La Plaza de Armas (Puente Tablas) | 6,209 |
| Grañena Baja | 12,150 |
| Polideportivo de Martos | 17,058 |
| Venta del Rapa | 18,049 |
| Venta del Llano | 19,063 |
| Cortijo de la Torre | 24,471 |
| Cortijo del Puerto | 24,855 |
| Cerro de los Vientos | 28,161 |

**Gold (`data/eval_questions.py`, Q33):**

```text
Los yacimientos en un radio de 30 km de la capital de Jaén son los siguientes:
- Marroquíes Bajos, en Jaén (Jaén, ES). Coordenadas: longitud -3.783589, latitud 37.782748.
- Cerro de la Horca, en La Guardia de Jaén (Jaén, ES). Coordenadas: longitud -3.726723, latitud 37.774099.
- La Plaza de Armas (Puente Tablas), en Jaén (Jaén, ES). Coordenadas: longitud -3.749796, latitud 37.810007.
- Grañena Baja, en Jaén (Jaén, ES). Coordenadas: longitud -3.773173, latitud 37.872946.
- Polideportivo de Martos, en Martos (Jaén, ES). Coordenadas: longitud -3.975795, latitud 37.718222.
- Venta del Rapa, en Mancha Real (Jaén, ES). Coordenadas: longitud -3.602263, latitud 37.828880.
- Venta del Llano, en Mengíbar (Jaén, ES). Coordenadas: longitud -3.785212, latitud 37.935957.
- Cortijo de la Torre, en Arjona (Jaén, ES). Coordenadas: longitud -4.012287, latitud 37.898171.
- Cortijo del Puerto, en Castillo de Locubín (Jaén, ES). Coordenadas: longitud -3.894432, latitud 37.556631.
- Cerro de los Vientos, en Baeza (Jaén, ES). Coordenadas: longitud -3.546180, latitud 37.928296.
```

**Nota del gold (`data/eval_gold_labels.py`, Q33):** “Haversine <= 30 km from Jaén capital (37.7651913, -3.7903594); 10 sites. retrieve_filtered returned the same 10 with GEO_USE_CITY_COORDS=1 on 2026-10-22.” `verified: True`.

**Comparación:** mismo conjunto de 10 yacimientos. El agente usa el punto IGN de Jaén (`37.764576, -3.790869`); el gold usa `37.7651913, -3.7903594`. La diferencia es de ~80 m y no cambia el conjunto, solo los decimales de `distance_km`.

**Comando del agente:**

```bash
env_gis/bin/python -m src.gis.cli within \
  --input data/ingesta/geojson/c14_v2.geojson \
  --center 37.764576,-3.790869 --radius-km 30 \
  --output /tmp/q33.gpkg --json
# después: dedup por yacimiento_id
```

### Q34 — yacimientos a menos de 20 km de Ca Na Costa

**Pregunta:**

> Yacimientos en un radio de 20 km del yacimiento de Ca Na Costa.

**Respuesta del agente:** **4 yacimientos únicos**.

| Yacimiento | km |
|---|---:|
| Ca Na Costa | 0,000 |
| Cap de Barbaria II | 8,938 |
| Sa Cala | 9,819 |
| Can Sergent I | 18,854 |

**Gold (`data/eval_questions.py`, Q34):**

```text
Los yacimientos en un radio de 20 km del yacimiento de Ca Na Costa son los siguientes:
- Ca Na Costa, en Formentera (Illes Balears, ES). Coordenadas: longitud 1.451266, latitud 38.727922.
- Cap de Barbaria II, en Formentera (Illes Balears, ES). Coordenadas: longitud 1.400970, latitud 38.657782.
- Sa Cala, en Formentera (Illes Balears, ES). Coordenadas: longitud 1.552200, latitud 38.688005.
- Can Sergent I, en Sant Josep de Sa Talaia (Illes Balears, ES). Coordenadas: longitud 1.345297, latitud 38.876014.
```

**Nota del gold (`data/eval_gold_labels.py`, Q34):** “Haversine <= 20 km from Ca Na Costa (38.727922, 1.451266); 4 sites. retrieve_filtered returned the same 4 on 2026-10-22.” `verified: True`.

**Comparación:** mismo conjunto de 4 yacimientos. Ca Na Costa se incluye a sí misma a 0 km; el agente la obtuvo del corpus, no del gazetteer, porque es un yacimiento y no un núcleo de población del IGN.

**Comando del agente:**

```bash
# coordenadas de Ca Na Costa leídas de c14_v2.geojson: 38.727922, 1.451266
env_gis/bin/python -m src.gis.cli within \
  --input data/ingesta/geojson/c14_v2.geojson \
  --center 38.727922,1.451266 --radius-km 20 \
  --output /tmp/q34.gpkg --json
# después: dedup por yacimiento_id
```

**Extensión con provincia (2026-11-04):** si se encadena `join-admin` sobre la salida de `within` con `data/geo/cache/provincias.gpkg`, los 4 yacimientos quedan en **Illes Balears**. `Sa Cala` es `province_source = nearest` (snap costero de 5 km); los otros tres son `polygon`. Comando:

```bash
env_gis/bin/python -m src.gis.cli join-admin \
  --input /tmp/q34.gpkg \
  --boundaries data/geo/cache/provincias.gpkg \
  --output /tmp/q34_prov.gpkg --json
```

### Resumen de coincidencia

| Pregunta | Agente | Gold | ¿Coincide? |
|---|---|---|---|
| Q2 | Eras del Alcázar, 46,317 km | Eras del Alcázar (“about 50 km”) | sí |
| Q20 | 24 yacimientos | 23 en el texto; 24 aprobados (incluye Verdelpino) | sí, con matiz: Verdelpino |
| Q33 | 10 yacimientos | 10 yacimientos | sí (mismo conjunto) |
| Q34 | 4 yacimientos | 4 yacimientos | sí (mismo conjunto) |

**Matiz importante:** Q5, Q6, Q18 y Q19 siguen sin lanzarse; son preguntas de la *ruta geo* del RAG, pero no son solo GIS: necesitan recuperación en Weaviate y contexto de artículos. El subagente GIS puede calcular radios y distancias, pero la respuesta arqueológica final la produce la ruta RAG, no este agente.

## 13. Glosario mínimo

| Término | Qué es |
|---|---|
| **Gazetteer** | Diccionario de nombres de lugares con coordenadas |
| **CLI** | Programa que se usa escribiendo comandos |
| **Agente** | LLM que entiende la pregunta y decide qué comando usar |
| **Skill** | Manual de instrucciones que el agente lee antes de actuar |
| **CRS** | Sistema de coordenadas (p. ej. EPSG:4326) |
| **Haversine** | Fórmula de distancia en línea recta sobre la esfera |
| **Buffer** | Polígono a una distancia alrededor de una geometría |
| **GeoPackage** | Fichero SQLite con capas GIS |
| **GeoJSON** | Fichero de texto con geometrías y propiedades |
| **NUTS3** | División estadística europea; en España equivale a provincias |
| **WFS** | Servicio web que devuelve capas GIS |
