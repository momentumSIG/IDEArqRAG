# Memoria de trabajo 2026 — IDEArq RAG (documento de contexto)

**Propósito:** este fichero resume todo el trabajo realizado en 2026 sobre el sistema RAG de IDEArq (corpus arqueológico BADDO/IDEArq). Está pensado como **contexto para un modelo de lenguaje** que ayude a redactar la memoria anual: contiene los hechos, nombres exactos, parámetros, números y rutas de fichero con los que redactar. Cada sección es autocontenida; los números tienen su fuente indicada.

**Repositorio:** `/mnt/netapp1/Store_CSIC/home/csic/usi/eag/idearq-rag` (las rutas de este documento son relativas a esa raíz).

## Resumen del año (1 párrafo)

En 2026 el proyecto pasó de una evaluación básica del RAG (julio: 30 preguntas, 3 LLMs, RAGAS + MRR) a un sistema con **búsqueda híbrida, reranking con modelo cross-encoder, grafo bibliográfico RDF, multiquery, ruta de recuperación geoespacial (Route B) y un agente GIS determinista**, todo escalado al supercomputador CESGA Finisterrae3 (Slurm, GPUs A100, Weaviate y Ollama como servicios gestionados por jobs). Se ejecutó una **rejilla completa de evaluación de 1.512 combinaciones × 34 preguntas (51.408 filas)** comparando 2 embeddings × 3 LLMs × 3 prompts × 3 temperaturas × 7 estrategias de recuperación × reranking on/off × grafo on/off, con juez RAGAS (Qwen3-4B-Instruct-2507 Q8_0). Los resultados preliminares muestran que la ruta geoespacial es el mayor salto de calidad (hit@10 = 0,88 global; 1,00 en sus 10 preguntas), que GTE supera a E5 en recuperación, y que la temperatura y few-shot apenas aportan (few-shot empeora).

## Cronología 2026 (reconstruida por evidencia de ficheros)

| Mes | Trabajo | Evidencia |
|---|---|---|
| Julio | Baseline del RAG (v3-SIMPLE, 30 preguntas, 3 LLMs, RAGAS + MRR/hit) | `docs/phase1-phase2-results.md`, `data/results/eval_v3_baseline_*.csv` (2026-07-23→31) |
| Agosto | Commits de infraestructura: ruta geográfica, scripts de evaluación, estrategia de evaluación A–G; cambio de licencia Apache 2.0 → CC BY-SA 4.0 | `.git/logs/HEAD`, `docs/eval-strategy.md` |
| Septiembre | Ablaciones de recuperación (round 2: hit@10 0,688 → 0,844); scripts de reindexado GTE/E5; ablation runs desde el 23-09 | `odd/tasks/eval-round2-retrieval-and-labels.md`, `data/results/eval_ablation_retrieval_*.csv`, `src/reindex_gte_e5.py` |
| Octubre (1.ª mitad) | Round 3: preguntas de radio Q33/Q34 + comparación GPU; congelación de prompts en `data/prompts.json`; Weaviate+Ollama persistentes en nodo ilk | `odd/tasks/eval-round3-radius-and-graph.md` (job 10922983, 22-10), `odd/tasks/prompts-freeze-weaviate.md`, `odd/tasks/rag-services-persistent.md` |
| Octubre (2.ª mitad) | **Rejilla completa "todo con todo"**: job fullgrid GTE (26-10) + shards E5×Phi (27-10), E5×Qwen (27-10), E5×Llama (28-10); análisis GTE×Phi; Route B slide docs | `data/results/bridge_3emb_full_*.csv`, `docs/analisis-gte-phi-20261027.md`, `docs/route-b-slide-y-ejemplos-20261029.md` |
| Noviembre | Análisis GIS agent (03-11); caídas de Weaviate por expiración de jobs y migraciones de nodo → filas con error; herramienta de deduplicación; jobs de reparación con `RESUME=1`; guion de presentación de 15 min (versión público general + SIG) | `docs/gis-agent-analisis-2026-11-03.md`, `scripts/dedupe_bridge_csv.py`, `docs/guion-15min-RAG_BADDO*.md` |

## Componentes nuevos añadidos en 2026

### 1. Búsqueda híbrida (vectorial + BM25)

- Implementada con el híbrido nativo de Weaviate (`query.hybrid`); `alpha` controla el peso: `alpha=0` todo BM25, `alpha=1` todo vectorial.
- Estrategias: `hybrid_0.3` (30 % vector / 70 % BM25), `hybrid_0.5` (50/50), `hybrid_0.7` (70 % vector / 30 % BM25).
- Propiedades BM25 indexadas: `content`, `tipologia_crono`, `unidad_territorial`.
- Ficheros: `scripts/run_fase.py` (`hybrid_search`, líneas ~488-493), `scripts/run_bridge.py` (~376-378).

### 2. Reranking con cross-encoder

- Modelo: **`BAAI/bge-reranker-v2-m3`** (CrossEncoder), en `src/reranker.py`.
- Pipeline: recupera `RERANK_K_RETRIEVAL=10` candidatos, reordena y conserva los `RERANK_TOP_N=5` mejores.
- Dimensión de la rejilla: `use_rerank` off/on (columnas rr0/rr1 en los CSV).

### 3. Grafo bibliográfico (RDF)

- Construcción con **Morph-KGC** desde mapeo YARRRML (`notebooks/graph/mapping-idearq.yarrrml`), sobre la ontología `idearq-biblio-v6.ttl` (BIBO 1.3).
- Fuente de datos: `data/biblio-graph/referencias_clean.csv` (1.174 artículos) + tópicos de OpenAlex (`keywords_openalex_idearq.csv`, 662 filas).
- Resultado materializado: **`data/biblio-graph/idearq-graph-instances-dedup-v3.nt` — 22.938 tripletas, 2.409 autores, 318 organizaciones** (fuente: `data/biblio-graph/README.md`).
- Uso en el RAG: bandera `graph_context` (g0/g1); consulta SPARQL contextual (`sparql_biblio(question)`) cuyo resultado se añade tras el contexto de los PDFs, `GRAPH_TOP_N=5`.
- Notebooks: `notebooks/graph/rag-graph-ontologia-mapeo.ipynb`, `normalizar-autores-v2.ipynb`.

### 4. Multiquery

- Estrategias `mq_vector` y `mq_hybrid_0.5`: la pregunta original + **4 variantes generadas por LLM**, fusionadas con **RRF (k=60)**.
- Generador: `hf.co/unsloth/Qwen3-4B-Instruct-2507-GGUF:Q8_0`, temperatura 0.2, `MQ_GENERATOR_NUM_CTX=4096`, `MQ_GENERATOR_NUM_PREDICT=256` (límites añadidos en 2026 para corregir un hang del generador).
- Ficheros: `scripts/run_fase.py` (~96-97, 569-576, 86-89), `scripts/run_bridge.py` (~379-389).

### 5. Ruta geoespacial (Route B)

- Fichero: `src/geo_route.py` (extraído del notebook `notebooks/evaluation/viz-geo-check.ipynb`).
- Qué hace: `plan_geo_query()` interpreta la pregunta (lugar, radio, fecha/c14) → `retrieve_filtered()` filtra y prioriza candidatos georreferenciados → `cap_per_file()` limita a 3 chunks por fichero → haversine para distancias (R=6371 km).
- Coordenadas de capitales: tabla `data/geo/capitales_provincias.csv` (50 filas, IGN), activable con `GEO_CITY_COORDS_FILE` + `GEO_USE_CITY_COORDS=1`.
- Se activa en **10 de las 34 preguntas** (qids 2, 4, 5, 6, 7, 8, 19, 20, 33, 34); con fallback a vector cuando el plan falla.
- Estrategia en la rejilla: `geo_route` (Route B). Resultado clave: en sus 10 preguntas, **hit@10 = 1,000 vs 0,200 del vector puro**.

### 6. Agente GIS (determinista)

- Fichero: `src/gis/cli.py` con subcomandos `resolve`, `distance`, `buffer`, `within`, `join-admin`; módulos `gazetteer.py`, `distance.py`, `geometry.py`; gazetteer generado por `scripts/build_gazetteer.py`.
- Diferencia con Route B: el agente GIS es una **herramienta CLI para un subagente** (OpenCode: `.opencode/agents/gis.md`, `.opencode/skills/gis/SKILL.md`) que responde preguntas GIS directamente; Route B es una **estrategia de recuperación dentro del pipeline RAG**.
- Ejemplos verificados: capital más cercana a Eras del Alcázar = Jaén (46,267 km); radio de 20 km de Ca Na Costa = 4 yacimientos únicos (0,0 / 8,938 / 9,819 / 18,854 km).
- Docs: `docs/gis-agent-guia.md`, `docs/gis-subagent.md`, `docs/gis-agent-analisis-2026-11-03.md`, `docs/gis-agent-respuestas-2026-11-03.md`.

## Diseño de la evaluación 2026

### Rejilla completa ("todo con todo")

| Dimensión | Valores |
|---|---|
| Embeddings | `gte-multilingual-base`, `e5-large-instruct` (colecciones propias, chunking 800/50) |
| LLMs | `Llama-3.2-3B-Instruct`, `Phi-4-mini-instruct`, `Qwen3-4B-Instruct-2507` |
| Prompts | `zero_shot`, `one_shot`, `few_shot` (congelados en `data/prompts.json`) |
| Temperatura | 0.3 / 0.5 / 0.7 |
| Estrategias (7) | `vector`, `hybrid_0.3`, `hybrid_0.5`, `hybrid_0.7`, `mq_vector`, `mq_hybrid_0.5`, `geo_route` |
| Reranking | off (rr0) / on (rr1) |
| Grafo biblio | off (g0) / on (g1) |
| Preguntas | 34 |
| **Total** | **1.512 combinaciones × 34 preguntas = 51.408 filas** |

- Constantes: `CANDIDATE_K=10`, `CONTEXT_K=5`, `CAP_PER_FILE=3` (3 chunks máximo por fichero; nota: cambia la comparabilidad con el baseline de julio sin cap).
- Métricas de recuperación: `hit_at_k`, `reciprocal_rank`, `mrr_at_5`; métricas RAGAS: `faithfulness`, `context_precision`, `context_recall`, `answer_correctness`.
- **Juez RAGAS:** `Qwen3-4B-Instruct-2507 Q8_0` (decisión de diseño: juez pequeño) con `RAGAS_JUDGE_NUM_PREDICT=2048`. Nota: el juez 4B produce `OutputParserException` en algunos prompts → cobertura parcial de métricas RAGAS (~86 % en answer_correctness); las métricas de recuperación no se ven afectadas.
- Runners: `scripts/run_fase.py` (fases A–G), `scripts/run_bridge.py` (rejilla), `scripts/eval-bridge.sbatch` (job GPU Slurm).

### Infraestructura de evaluación (CESGA Finisterrae3)

- Partición `medium` para evaluación: 1× A100, 48 h, 32 CPUs, CUDA 12.8.
- **Ollama privado por job** (`scripts/eval-bridge.sbatch` ~95-130): se levanta dentro del job en `127.0.0.1:11435`, modelos GGUF en `$REPO/ollama/models`, nunca el servicio compartido; `OLLAMA_MAX_LOADED_MODELS=2`, `OLLAMA_NUM_PARALLEL=16` en los jobs del juez 4B.
- **Weaviate como servicio de 7 días** (`scripts/weaviate-long-7d.sbatch`): partición `long`, CPU-only, imagen Singularity `weaviate-1.33.0.sif`, escribe el endpoint en `services-weaviate.env` (nodo ilk). Los jobs de evaluación lo leen al arrancar.
- Lección operativa aprendida: si Weaviate migra de nodo o expira a mitad de evaluación, se generan filas con error `Connection refused`. Mitigación: escritura por combo en CSV + `RESUME=1` para reanudar solo lo que falta + `scripts/dedupe_bridge_csv.py` (dedup por `(combo, question_id)`, preferencia por filas sin error, salida `*_deduped.csv`, nunca sobrescribe el original).

## Resultados principales (con fuente)

### Recuperación (rejilla GTE×Phi, fullgrid, rr0, g0 — `docs/analisis-gte-phi-20261027.md`)

| Estrategia | hit@10 | MRR@10 | Comentario |
|---|---:|---:|---|
| `geo_route` (global, 34 q) | **0,8824** | **0,6525** | hit@5 = 0,8235 |
| `hybrid_0.7` | 0,6765 | — | mejor no-geo |
| `vector` | 0,6471 | — | baseline |
| `mq_hybrid_0.5` | — | 0,4646 | |
| `hybrid_0.3` | 0,4412 | — | peor |

- Route B en **sus 10 preguntas**: hit@10 **1,000** vs 0,200 del vector puro (+0,800); MRR@10 0,825 vs 0,117. La respuesta final mejora claramente en Q33, Q34 y Q8 (narrativa: "respondía antes, pero mal" — Q33 daba 2 yacimientos diciendo que había información insuficiente).
- RAGAS fullgrid: faithfulness 0,3340 (n=2.069), context_precision 0,6699 (n=2.141), context_recall 0,3220 (n=2.038), answer_correctness 0,2769 (n=1.842, cobertura 86 %).

### Evolución por rondas

| Ronda | Resultado | Fuente |
|---|---|---|
| Julio (30 q, 3 LLMs) | mejor answer_correctness 0,2223 (Qwen3-4B) | `docs/phase1-phase2-results.md` |
| Round 2 | hit@10 0,688 → 0,844 (corrección de etiquetas y retrieval) | `odd/tasks/eval-round2-retrieval-and-labels.md` |
| Round 3 (22-10) | `vector` 30/34 preguntas (hit@10 0,882, MRR 0,653); Q33/Q34 rank 1 | `odd/tasks/eval-round3-radius-and-graph.md` |

### Análisis transversal (preliminar, noviembre 2026 — pendiente de reparar 2 shards)

- **GTE supera a E5 en recuperación**: hit@10 ~0,635 vs ~0,517.
- Mejor configuración no-geo: GTE + Llama-3.2-3B + `one_shot` + t0.5 + `hybrid_0.7` + rr0 + g0 → answer_correctness **0,4589**.
- **Temperatura: sin efecto** (diferencias < 1 punto porcentual en answer_correctness; no afecta al retrieval por construcción).
- **`few_shot` empeora consistentemente** la answer_correctness (p. ej. E5×Phi: 0,391 → 0,132); hipótesis: los ejemplos desplazan evidencia y anclan estilo en modelos pequeños. Recomendación: `zero_shot`/`one_shot`.
- Reranking y grafo biblio: efecto muy pequeño en esta rejilla con cap_per_file=3; no recomendados por defecto.
- Estado de los CSV finales (18-11-2026): E5×Phi y E5×Llama completos y limpios (8.568 filas, 0 errores); GTE y E5×Qwen en reparación (4.006 y 1.734 filas con error, jobs `11725712`/`11725713`); el job GTE quedó a 3 h de terminar su pasada de verificación en el momento de escribir esto.

## Trabajo adicional de 2026

- **Métricas de respuesta deterministas** sin juez LLM (`src/answer_metrics.py`, test en `tests/test_answer_metrics.py`).
- **Reindexado por embedding** (`src/reindex_gte_e5.py`): colecciones separadas por embedding, chunking 800/50 (p. ej. `IdearqGTE_800_50_v2`, `IdearqMiniLM_800_50_v2`).
- **Tooling GIS/geo**: `build_gazetteer.py`, `build_admin_boundaries.py`, `enrich_geo_properties.py`, `eval_gis_gazetteer.py`, `backfill_c14_dates.py`.
- **Helpers de evaluación**: `eval_summary.py`, `merge_bridge_csv.py`, `simulate_cap_per_file.py`, `simulate_region_resolver.py`; sondas de preguntas (`q1_jaen_probe_qwen3.py`, `q4_valencina_probes_qwen3.py`, probe de Cueva del Mirón con `lookup_by_date`).
- **Diagnósticos documentados**: `docs/probe-neolitico-peninsular-20261027.md` (límite del resolver de superlativos de fecha: usa `bp_max` global, no por periodo), `docs/dataciones-property.md` (propiedades `bp_values`/`dataciones_c_14`), `docs/rag-evaluation-known-issues.md` (registro de fallos), `docs/geo-filter-route.md` (log de trabajo de Route B).
- **Divulgación**: presentación JIIDE de 15 min (`docs/RAG_BADDO_v1.pdf` + guiones `docs/guion-15min-RAG_BADDO.md` para público SIG y `docs/guion-15min-RAG_BADDO_publico-general.md` para público general).
- **Gestión documental del trabajo**: 11 documentos de tarea en `odd/tasks/` (eval-strategy-phases, rag-services-persistent, prompts-freeze-weaviate, geo-route-hardening, geo-filter-route, eval-round2, eval-round3, eval-bridge-3emb-rerank, gis-subagent, openalex-topics-graph, doc-uri-y-dedup-determinista) + espejo de memoria persistente (Engram).

## Estado abierto / siguiente pasos (a cierre de 2026)

1. Terminar las reparaciones de GTE y E5×Qwen (jobs `11725712`/`11725713`) y deduplicar → CSV finales limpios de los 4 shards.
2. Comparación final GTE vs E5 y decisión de la configuración de producción recomendada.
3. Pasa de RAGAS a una pasada de reparación de métricas incompletas (mismo juez 4B, más tokens, menos concurrencia, salida `*_ragas_repaired.csv`).
4. Resolver la limitación del resolver de superlativos de fecha (`bp_max` global vs por periodo; región "peninsular" sin resolver).
5. Evaluar el agente GIS frente a Route B como ruta para preguntas geoespaciales complejas.

## Inventario rápido de ficheros clave

| Área | Rutas |
|---|---|
| Runners | `scripts/run_fase.py`, `scripts/run_bridge.py`, `scripts/eval-bridge.sbatch`, `scripts/weaviate-long-7d.sbatch`, `scripts/dedupe_bridge_csv.py` |
| Componentes | `src/geo_route.py`, `src/reranker.py`, `src/gis/cli.py`, `src/answer_metrics.py`, `src/reindex_gte_e5.py`, `src/config.py` |
| Grafo | `notebooks/graph/mapping-idearq.yarrrml`, `data/biblio-graph/idearq-graph-instances-dedup-v3.nt`, `data/biblio-graph/README.md` |
| Geo | `data/geo/capitales_provincias.csv`, `data/geo/README.md`, `data/geo/SOURCES.md` |
| Resultados | `data/results/bridge_3emb_full_*.csv`, `eval_v3_baseline_*.csv`, `eval_ablation_retrieval_*.csv` |
| Análisis | `docs/analisis-gte-phi-20261027.md`, `docs/route-b-slide-y-ejemplos-20261029.md`, `docs/gis-agent-analisis-2026-11-03.md` |
| Presentación | `docs/RAG_BADDO_v1.pdf`, `docs/guion-15min-RAG_BADDO.md`, `docs/guion-15min-RAG_BADDO_publico-general.md` |
| Log de trabajo | `odd/tasks/*.md` (11 documentos) |
