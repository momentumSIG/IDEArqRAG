# Análisis completo de la rejilla 2026 — estado 22-11-2026

**Qué es:** análisis detallado y crítico de la rejilla completa "todo con todo" (2 embeddings × 3 LLMs × 3 prompts × 3 temperaturas × 7 estrategias × rerank × grafo × 34 preguntas = 1.512 combos / 51.408 filas). **Estado final 02-12-2026: los 4 shards completos y con 0 filas con error.** Las cifras de las tablas de recuperación (rr0) coinciden con el análisis del 22-11; lo que cambia es el cierre: la celda rr1+g1 de GTE está completa y las medias RAGAS se recalculan con n definitivo.

**Reproducibilidad:** GTE = `data/results/bridge_3emb_full_fullgrid_20261026_124858_deduped_final.csv` (dedup final del 02-12, ya sin filas E5 antiguas ni errores); E5 = los 3 `*_deduped.csv` de shard; script de cálculo `/tmp/opencode/analyze_grid.py` (no duradero: regenerar de este doc). Todas las tablas de recuperación usan solo filas `labelled=True` sin error, salvo que se indique.

## Resumen ejecutivo

1. **GTE es claramente mejor embedding en recuperación**: vector hit@10 **0,647 vs 0,529** de E5 (+11,8 pp); MRR@10 0,444 vs 0,381. Con `geo_route`: 0,882 vs 0,706.
2. **Route B es el componente de mayor impacto**: en sus 10 preguntas logra **hit@10 = 1,000 con ambos embeddings** (vector puro: 0,200 GTE / 0,400 E5). Su ventaja global (0,882 GTE) viene del fallback vectorial en las otras 24 preguntas, no de un mejor Route B por sí mismo.
3. **El juez de diseño: `hybrid_0.7` solo gana con GTE** (0,676 vs 0,647 del vector); con E5 ninguna híbrida supera al vector puro, y `hybrid_0.3` es la peor estrategia en ambos (0,441/0,412).
4. **Multiquery ayuda poco y solo en E5** (mq_vector 0,534 vs 0,529); en GTE el vector simple (0,647) supera a mq_vector (0,601). El mejor MRR@10 no-geo de GTE es `mq_hybrid_0.5` (0,465).
5. **Reranking no cambia hit@10 (por construcción) pero sí mejora el contexto**: vector hit@5 pasa de 0,441 → 0,500 en E5 (+5,9 pp) y de 0,559 → 0,588 en GTE. En GTE, sin embargo, **el MRR@5 empeora levemente con rerank** (0,432 → 0,415): mete el gold al top-5 pero no siempre arriba.
6. **LLM**: Qwen3-4B es el mejor generador (answer_correctness 0,375 E5 / 0,391 GTE), Llama-3.2-3B cerca (0,370/0,364), Phi-4-mini claramente peor (0,292/0,277).
7. **`few_shot` es la peor opción de prompt global** (0,270 en ambos embeddings vs ~0,38-0,39), con una excepción sorprendente en geo_route (§9).
8. **Temperatura: irrelevante** (diferencias ≤ 1 pp).
9. **4 preguntas fallan siempre** (hit@10 = 0 en todo el grid): q21, q24, q25, q29 — las cuatro son "compleja" y tres en francés/portugués/temáticas transversales. Otras 4 geoespaciales (q2, q5, q6, q7) solo las resuelve geo_route.

## 1. Cobertura y estado de los datos

| Fuente | Filas | OK | Error | Combos |
|---|---:|---:|---:|---:|
| GTE (`..._deduped_final.csv`) | 25.704 | 25.704 | 0 | 756 |
| E5 × Phi | 8.568 | 8.568 | 0 | 252 |
| E5 × Llama | 8.568 | 8.568 | 0 | 252 |
| E5 × Qwen | 8.568 | 8.568 | 0 | 252 |
| **Total** | **51.408** | **51.408** | **0** | **1.512** |

- **Rejilla completa y limpia**: 51.408 filas válidas, 0 errores, en los 4 shards. Las 1.836 filas con error que GTE tenía el 22-11 se cerraron el **27-11** (job `11817284` murió por OOM; la pasada encadenada `12025830` con `OLLAMA_NUM_PARALLEL=8` —la mitad de slots de KV-cache— completó los 523 registros restantes en 3 h 44 min con `exit=0`).
- **Sanidad importante**: el CSV original `fullgrid` contiene filas E5 antiguas (de los primeros días del job, antes de convertirlo a GTE-only). Si se agrupa por embedding sin filtrar, contaminan las estadísticas E5 (p. ej. Phi llegaba a n=3.502 filas etiquetadas en vez de 2.142). Este análisis **excluye** esas filas; cualquier recálculo futuro debe hacer lo mismo.

## 2. Recuperación por estrategia × embedding (rr0, g0)

| Estrategia | GTE hit@10 | GTE MRR@10 | GTE hit@5 | E5 hit@10 | E5 MRR@10 | E5 hit@5 |
|---|---:|---:|---:|---:|---:|---:|
| `vector` | 0,647 | 0,444 | 0,559 | 0,529 | 0,381 | 0,441 |
| `hybrid_0.3` | 0,441 | 0,344 | 0,412 | 0,412 | 0,336 | 0,412 |
| `hybrid_0.5` | 0,588 | 0,409 | 0,559 | 0,441 | 0,371 | 0,412 |
| `hybrid_0.7` | **0,676** | 0,459 | 0,559 | 0,500 | 0,385 | 0,441 |
| `mq_vector` | 0,601 | 0,430 | 0,513 | **0,534** | 0,403 | 0,484 |
| `mq_hybrid_0.5` | 0,614 | **0,465** | 0,576 | 0,500 | 0,373 | 0,487 |
| `geo_route` | **0,882** | **0,653** | **0,824** | **0,706** | **0,550** | **0,647** |

(n = 918 por celda = 27 combos × 34 preguntas.)

**Lectura crítica:**

- GTE gana a E5 en **todas** las estrategias excepto… ninguna: gana en las 7. La ventaja es mayor en `geo_route` (+17,6 pp) y `hybrid_0.7` (+17,6 pp), menor en multiquery (+6,7 pp).
- `hybrid_0.3` (70 % BM25) es mala en ambos: el léxico puro no compensa la pérdida semántica en un corpus arqueológico multilingüe (enunciados en ES/EN/FR/PT).
- La asíntota del híbrido es coherente: a más peso vectorial, mejor (0,3 < 0,5 < 0,7), y `hybrid_0.7` solo supera al vector con GTE. Con E5, el híbrido **nunca** supera al vector: el modelo de embedding de E5 es más débil y BM25 no lo rescata.
- El hueco hit@10 → hit@5 (lo que pierde el generador) es pequeño con GTE (0,882 → 0,824 en geo_route) y mayor con E5 (0,706 → 0,647).

## 3. Efecto del reranking y del grafo (estrategia `vector`)

| Config | E5 hit@10 | E5 hit@5 | E5 MRR@5 | GTE hit@10 | GTE hit@5 | GTE MRR@5 |
|---|---:|---:|---:|---:|---:|---:|
| rr0 g0 | 0,529 | 0,441 | 0,368 | 0,647 | 0,559 | 0,432 |
| rr1 g0 | 0,529 | **0,500** | 0,383 | 0,647 | **0,588** | 0,415 |
| rr0 g1 | 0,529 | 0,441 | 0,368 | 0,647 | 0,559 | 0,432 |
| rr1 g1 | 0,529 | 0,500 | 0,383 | 0,647 | 0,588 | 0,415 |

**Hallazgo metodológico clave:** hit@10 y MRR@10 son **idénticos por construcción** en las cuatro celdas. El reranking (`bge-reranker-v2-m3`, k=10 → top-5) reordena los mismos 10 candidatos y el grafo biblio añade texto *después* de la selección: ninguno puede cambiar lo que hay en los 10 candidatos. **Consecuencia: cualquier conclusión "el reranking no ayuda" basada en hit@10 es vacía — hay que mirar hit@5/MRR@5 o las métricas de respuesta.**

Mirando el contexto real (hit@5/MRR@5):

- El reranking **sí sube el hit@5**: +5,9 pp en E5, +2,9 pp en GTE. Mete el gold en el top-5 con más frecuencia.
- Pero en GTE **el MRR@5 baja** (0,432 → 0,415): el reranker mete el gold al top-5 pero a menudo no en primera posición. Neto: recupera casos, pierde precisión de orden.
- El grafo biblio (g1) **no cambia ninguna métrica de recuperación ni de contexto** (por diseño). Su único efecto posible es en la calidad de la respuesta, vía RAGAS.

### Por qué el reranking no puede mover hit@10 (explicación paso a paso)

El pipeline de recuperación funciona en dos etapas:

```
Etapa 1 (retrieval):  Weaviate → 10 candidatos (CANDIDATE_K=10)   ← aquí se decide hit@10
Etapa 2 (reranking):  bge-reranker-v2-m3 puntúa esos MISMOS 10 → elige top-5
Etapa 3 (contexto):   los 5 elegidos pasan al LLM               ← aquí se decide hit@5
```

- `hit@10` pregunta: **"¿está el gold entre los 10 candidatos?"** El reranker no añade ni quita candidatos: solo reordena y recorta dentro de ese mismo conjunto de 10. El conjunto no cambia → la métrica de conjunto no puede cambiar. Es aritmética, no empírica.
- `hit@5` pregunta: **"¿el gold llega al LLM?"** Eso SÍ depende del reranker: decide cuáles 3-5 de los 10 se presentan al modelo.

Analogía: en una prueba con 10 finalistas en una sala, el reranker decide quiénes 5 suben al escenario. Preguntar "¿está el ganador en la sala?" (hit@10) no depende del seleccionador; preguntar "¿el ganador subió al escenario?" (hit@5) sí.

**Consecuencia práctica:** para evaluar el reranking, usa hit@5/MRR@5 (lo que llega al LLM) o las métricas de respuesta — nunca hit@10. Y los datos lo confirman: con rr1 el gold entra más a menudo al top-5 (E5: 0,441 → 0,500; GTE: 0,559 → 0,588), aunque en GTE no siempre gana la primera posición (MRR@5 0,432 → 0,415).

## 4. LLM × embedding (answer_correctness, rr0 g0)

| LLM | E5 ans | GTE ans |
|---|---:|---:|
| Qwen3-4B-Instruct-2507 | **0,375** | **0,391** |
| Llama-3.2-3B-Instruct | 0,370 | 0,364 |
| Phi-4-mini | 0,292 | 0,277 |

(n = 2.142 por celda.) El retrieval es idéntico entre LLMs (por construcción). **Phi-4-mini es el peor generador en ambos embeddings** (~8-11 pp por debajo). Qwen3-4B gana, pero la diferencia con Llama-3.2-3B es pequeña (1-2,7 pp) y con 34 preguntas no es estadísticamente robusta.

## 5. Prompt y temperatura (answer_correctness, rr0 g0)

| Factor | E5 | GTE |
|---|---:|---:|
| `few_shot` | 0,270 | 0,270 |
| `one_shot` | 0,389 | 0,389 |
| `zero_shot` | 0,394 | 0,382 |
| t = 0.3 / 0.5 / 0.7 | 0,340 / 0,346 / 0,343 | 0,338 / 0,336 / 0,346 |

- `few_shot` cae **11-12 pp** respecto a zero/one_shot, de forma consistente en ambos embeddings y los 3 LLMs. Mecanismo probable: los ejemplos fijos desplazan evidencia del contexto y anclan el estilo de respuesta en modelos pequeños.
- Temperatura: sin señal (≤ 1 pp). No afecta al retrieval por construcción.

## 6. Route B en detalle (rr0 g0)

| Conjunto | Estrategia | GTE hit@10 | GTE MRR@10 | E5 hit@10 | E5 MRR@10 |
|---|---|---:|---:|---:|---:|
| Global (34 q) | `geo_route` | 0,882 | 0,653 | 0,706 | 0,550 |
| Global (34 q) | `vector` | 0,647 | 0,444 | 0,529 | 0,381 |
| **Sus 10 preguntas** | `geo_route` | **1,000** | **0,825** | **1,000** | **0,825** |
| Sus 10 preguntas | `vector` | 0,200 | 0,117 | **0,400** | 0,250 |

(n = 270 por celda de subconjunto.)

**Lectura crítica:**

- Route B resuelve **el 100 %** de sus 10 preguntas con ambos embeddings. La diferencia global GTE (0,882) vs E5 (0,706) **no es un mejor Route B**: es el fallback vectorial de las otras 24 preguntas, donde GTE es mejor embedding.
- Anomalía interesante: en las 10 preguntas geoespaciales, el **vector E5 (0,400) duplica al vector GTE (0,200)**. Con Route B ambas llegan a 1,000, así que en producción la diferencia desaparece — pero sugiere que las colecciones GTE y E5 no son equivalentes en ese subconjunto (chunking, orden de indexado o el propio espacio del embedding). Mérito de Route B mayor si el retrieval base era peor.

#### Desglose de la anomalía (drill-down por pregunta, vector rr0 g0)

| qid | GTE hit@10 | E5 hit@10 |
|---|---:|---:|
| q2 (Chalcolítico más lejano de Jaén) | 0,00 | 0,00 |
| q4 | 1,00 | 1,00 |
| q5 (Neolítico C. Valenciana) | 0,00 | 0,00 |
| q6 (megalítico peninsular) | 0,00 | 0,00 |
| q7 (C14 más antiguo Baleares) | 0,00 | 0,00 |
| q8 | 1,00 | 1,00 |
| q19 | 0,00 | 0,00 |
| **q20** | **0,00** | **1,00** |
| **q33 (radio 30 km capital de Jaén)** | **0,00** | **1,00** |
| q34 (radio 20 km Ca Na Costa) | 0,00 | 0,00 |

(n = 27 combos por celda.)

**La anomalía se explica completa con dos preguntas.** La diferencia 0,400 vs 0,200 no es una ventaja general de E5 en preguntas geo: se debe **íntegramente a q20 y q33**, donde E5 acierta en las 27/27 combos y GTE falla en las 27/27. En las otras 8 preguntas ambos embeddings se comportan idéntico.

- Es una diferencia **determinista y localizada**, no ruido: 27/27 vs 0/27 en las mismas preguntas (el retrieval es determinista: sin variar prompt/temp/LLM, la misma colección devuelve siempre los mismos 10 candidatos).
- **Resuelta mirando los candidatos reales** (columna `candidate_filenames` del CSV): el gold de q20 es **`c14_v2.geojson`** (fichero de datos C14) y q33 lo incluye entre sus 10 golds. Ese fichero **está indexado en ambas colecciones** (4.478 chunks `*c14*` en GTE y en E5, verificado por agregación en Weaviate), pero:
  - Con **GTE vector** nunca sale en el top-10 de q20/q33.
  - Con **E5 vector** aparece sistemáticamente en las posiciones 6-7.
  - Con **GTE + BM25 (`hybrid_0.7`)** sí sale (posiciones 7-8): el texto de los chunks C14 matchea **léxicamente** con la consulta, pero su similitud vectorial GTE queda fuera del top-10. E5 (*instruction-tuned*) mapea esas consultas de tipo "radio de X km de [topónimo]" más cerca del fichero de datos.
- **Raíz conceptual:** la respuesta canónica de q20/q33 vive en un **fichero de datos tabulares**, no en un artículo. El retrieval vectorial sobre chunks de artículo no era la herramienta correcta para ese patrón — es exactamente el hueco que Route B cubre (hit 1,000 con ambos embeddings).
- **Impacto en la decisión de producción: nulo.** Route B resuelve las 10 preguntas al 1,000 con ambos embeddings; la ventaja global de GTE (0,882 vs 0,706) viene de las 24 preguntas no-geo, donde GTE sí es sistemáticamente superior.
- Recordatorio: el hit global de geo_route es un **blend** (Route B en 10 preguntas + vector fallback en 24). Cualquier cifra "geo_route 0,882" citada fuera de contexto debe aclararlo.

## 7. Mejores configuraciones (rr0 g0)

**Por hit@10** (todas empatan entre combos geo_route porque prompt/temp/LLM no afectan retrieval):

- GTE: cualquier combo `geo_route` → **0,882** / MRR@10 0,653.
- E5: cualquier combo `geo_route` → **0,706** / MRR@10 0,550.

**Por answer_correctness** (n ≥ 30 preguntas con juez):

| # | GTE | E5 |
|---|---|---|
| 1 | **0,481** — Qwen3-4B · `few_shot` · t0.7 · `geo_route` (hit 0,882) | **0,467** — Llama-3.2-3B · `one_shot` · t0.7 · `geo_route` (hit 0,706) |
| 2 | 0,439 — Qwen3-4B · `few_shot` · t0.7 · `mq_vector` | 0,424 — Qwen3-4B · `few_shot` · t0.3 · `geo_route` |
| 3 | 0,424 — Llama-3.2-3B · `one_shot` · t0.7 · `hybrid_0.5` | 0,418 — Phi-4-mini · `zero_shot` · t0.5 · `mq_vector` |
| 4 | 0,418 — Qwen3-4B · `few_shot` · t0.5 · `mq_hybrid_0.5` | 0,413 — Qwen3-4B · `few_shot` · t0.5 · `geo_route` |
| 5 | 0,411 — Qwen3-4B · `few_shot` · t0.7 · `hybrid_0.7` | 0,401 — Phi-4-mini · `one_shot` · t0.5 · `vector` |

**Contraintuitivo y digno de nota:** los mejores answer_correctness de GTE llevan **`few_shot`**, que globalmente es el peor prompt. Interpretación prudente: con `geo_route` la evidencia es tan limpia y pertinente que el estilo few-shot deja de dañar (o incluso ayuda a estructurar); con retrieval pobre, few-shot amplifica el ruido. Con n=34 y cobertura parcial del juez, esto es una hipótesis, no un resultado confirmado. Para la configuración de producción recomendada: **Qwen3-4B + `zero/one_shot` + `geo_route` con GTE** sigue siendo la elección segura; el perfil few_shot+geo es candidata a estudio, no a producción.

## 8. RAGAS global (todas las filas ok, ambos rr/g)

| Métrica | E5 mean (n) | GTE mean (n) |
|---|---:|---:|
| faithfulness | **0,396** (21.912/25.704) | 0,372 (20.665/25.704) |
| context_precision | 0,675 (24.255) | 0,667 (22.672) |
| context_recall | **0,405** (23.966) | 0,353 (23.262) |
| answer_correctness | **0,340** (18.860) | 0,333 (17.693) |

**Lectura crítica (importante):** GTE **recupera mejor** (hit/MRR claramente superiores) pero **empata o pierde levemente en RAGAS de respuesta**. Tres causas probables, no excluyentes:

1. **Sesgo de cobertura**: GTE pierde ~27 % de filas de juez por fallos de parseo del juez 4B (OutputParserException); las filas que sí se juzgan no son una muestra aleatoria.
2. **El mejor contexto no garantiza mejor respuesta**: la generación es el cuello de botella (modelos de 3-4B), y la ventaja de retrieval de GTE se diluye en `answer_correctness`.
3. **context_recall RAGAS mide algo distinto** del hit@k our-labels (referencias del gold vs contexto); no son comparables directamente.

Cifra honesta para la memoria: *mejor retrieval ≈ +12 pp hit@10; mejor respuesta ≈ +1-2 pp (no significativa)*.

## 9. Preguntas límite (rr0 g0, todo el grid)

**Fallan siempre (hit@10 = 0 en las 27 combos × 2 embeddings):**

| qid | Enunciado (extracto) | Tipo |
|---|---|---|
| q21 | *Publications présentant des données paléogénétiques…* (francés) | compleja |
| q24 | *Que diferenças tipológicas existem entre a cerâmica Cardial e a Epicardial?* (portugués) | compleja |
| q25 | *¿Qué evidencias arqueológicas documentan el proceso de neolitización…?* | compleja |
| q29 | *¿Qué papel desempeñó la caza de grandes mamíferos…?* | compleja |

Son preguntas de **síntesis temática** o en **francés/portugués**: ni vector, ni híbrido, ni multiquery, ni grafo las resuelven. No son fallos de tuning: requieren otro mecanismo (resumen de corpus, QA semántico, o aceptar el límite).

#### Matiz crítico: retrieval 0 no significa respuesta inútil

Al cruzar con `answer_correctness` (juez, todas las filas ok), las 4 preguntas "fallidas" **no son las peor respondidas** — tres de ellas están por encima de la media del grid (0,34):

| qid | answer_correctness medio | filas con respuesta "buena" (≥ 0,5) |
|---|---:|---:|
| q21 (FR, paleogenética) | 0,334 | 224 / 1.014 (22 %) |
| q24 (PT, cerámica Cardial/Epicardial) | 0,418 | 420 / 1.137 (37 %) |
| q25 (ES, neolitización) | 0,461 | 459 / 912 (50 %) |
| q29 (ES, caza de grandes mamíferos) | **0,483** | **622 / 1.157 (54 %)** |

**Interpretación (corregida tras verificar el gold):** las preguntas complejas **ya llevan varios documentos gold** — q21: 4 PDFs, q24: 2, q25: 4, q29: 4 (p. ej. q21 = `1026_Material genetic_2017.pdf`, `1062_The beaker phenomenon_2018.pdf`, `977_UnexpectedCase_2017.pdf`, `1138_Insight_2021.pdf`). Así que hit@10 = 0 significa que **ninguno de esos 2-6 documentos aparece en el top-10**: es un fallo real de retrieval frente a las etiquetas, no una limitación del formato del gold.

El matiz positivo sigue en pie, por otra vía: el `ground_truth` de estas preguntas es un **texto de síntesis** (no "ve al doc X"), y el corpus contiene más documentos que sostienen esa síntesis de los etiquetados como gold. El retrieval trae chunks temáticamente afines (de ahí el 0,42-0,48 de answer_correctness) pero no los gold etiquetados. La distinción honesta: **"responder bien" ≠ "citar lo esperado"** — el sistema responde bien más a menudo de lo que la métrica document-level acredita.

- **Lección metodológica (matizada):** el statement-level **ya se mide vía RAGAS** — `context_recall` descompone el gold en claims y mide cobertura por el contexto, y `faithfulness` descompone la respuesta en claims y mide soporte por el contexto. Lo que falta para las complejas no es el concepto, sino (a) **cobertura completa sin juez** (RAGAS falla de parseo con el juez 4B y los fallos no son aleatorios) y (b) **dejar de usar hit@10 document-level como métrica principal de este tipo de pregunta**, donde mide "¿citaste los 4 PDFs?" y no "¿responde bien?". Ver glosario §13.
- **q21 es la única realmente débil** (0,334, 22 %): enunciado en francés, vocabulario muy especializado ("paléogénétique"). Aquí sí hay un problema real de cross-lingual retrieval.
- **Vías de mejora:** (a) auditoría experta del gold de las complejas para añadir documentos válidos no etiquetados; (b) métrica statement-level para las complejas; (c) para las multilingües, traducción de la consulta antes de recuperar.

**Solo las resuelve geo_route (hit@10 = 0,143 = 1 de 7 estrategias):** q2, q5, q6, q7 — dataciones y ubicaciones (Chalcolítico más lejano de Jaén, Neolítico Valenciana, megalítico peninsular, Balearics C14). Confirmación independiente de que Route B cubre exactamente el hueco del retrieval semántico en preguntas geo-temporales.

## 10. Cierre de las reparaciones (historia)

Las 4.006 filas con error que GTE acumuló por las caídas/migraciones de Weaviate se cerraron en tres pasadas encadenadas: `11725712` (11→25-11, límite Slurm), `11817284` (25→27-11, murió por OOM del runner), y `12025830` (27-11, `OLLAMA_NUM_PARALLEL=8`, 3 h 44 min, `exit=0`). Causa raíz del OOM: con `num_parallel=16` y juez a 8k de contexto, la KV-cache reservada por slot agotó la memoria en los combos rr1+g1 con prompts largos; la mitad de slots lo resolvió. **Resultado final: 27.064 filas GTE, 0 errores.**

## 11. Limitaciones del proyecto (redacción completa)

### 11.1 Del diseño de la evaluación

1. **34 preguntas como única unidad de análisis.** Todo n se agrupa en 34 preguntas correlacionadas entre sí (muchas comparten regiones, periodos y documentos gold). No hay test de significación; las diferencias < 5 pp entre configs no deben presentarse como robustas. Un grid 1.512×34 es amplio en configs pero estrecho en preguntas: el experimento es fuerte en *comparar configs*, débil en *estimar el valor absoluto* del sistema.
2. **Un solo corpus, un solo chunking (800/50), una sola colección por embedding.** No se evaluó sensibilidad al tamaño de chunk ni a la actualización del corpus.
3. **`cap_per_file=3`** cambia la comparabilidad con el baseline de julio (sin cap) y comprime el contexto a n_candidates 3-11; todos los números de este documento viven bajo cap.
4. **Un solo juez, una sola pasada.** Juez pequeño (Qwen3-4B Q8_0, decisión de diseño por coste): cobertura de métricas RAGAS 72-93 % por fallos de parseo, y los fallos no son aleatorios (se concentran en respuestas largas/verbose, p. ej. few-shot) → las medias RAGAS tienen sesgo de selección difícil de cuantificar sin la pasada de reparación.
5. **Etiquetas gold site-level.** El hit exige un yacimiento/fichero gold concreto en el top-k; en preguntas de síntesis (q21/q24/q25/q29) la respuesta es distribuida y el retrieval "parece" 0 con respuestas correctas la mitad de las veces (§9). El sistema está infra-medido para ese tipo de pregunta.
5b. **El juez y el generador Qwen son el mismo modelo.** Verificado en código: el generador Qwen3-4B-Instruct-2507 y el juez RAGAS cargan el **mismo fichero GGUF Q8_0** (`src/config.py:100` vs `RAGAS_JUDGE` en los jobs). En ~1/3 del grid (los combos con generador Qwen), el modelo se juzga a sí mismo. La literatura documenta el **sesgo de auto-preferencia**: los evaluadores LLM puntúan mejor sus propias generaciones, incluso a igualdad de calidad (Panickssery, Bowman & Feng, *"LLM Evaluators Recognize and Favor Their Own Generations"*, NeurIPS 2024 Oral, arXiv:2404.13076; también Zheng et al. 2023, MT-Bench, arXiv:2306.05685). **Consecuencia en nuestros datos:** la ventaja aparente de Qwen sobre Llama en answer_correctness (0,391 vs 0,364 en GTE; 0,375 vs 0,370 en E5, ≤ 2,7 pp) puede estar parcialmente inflada por ese sesgo — con 34 preguntas, la conclusión honesta es "Qwen y Llama indistinguibles; la ventaja de Qwen no está demostrada". Los combos Llama y Phi no están afectados (juez de otra familia).
6. **El global de `geo_route` es un blend** (Route B en 10 preguntas + vector fallback en 24). Cualquier cifra citada fuera de contexto debe desglosarlo.

### 11.2 De la interpretación de métricas

7. **hit@10/MRR@10 son invariantes al reranking y al grafo por construcción** (el reranker solo reordena los 10 candidatos; el grafo añade texto después). Evaluar rr/g con esas métricas es un error metodológico; usar hit@5/MRR@5 o métricas de respuesta (§3).
8. **MRR@10 vs MRR@5 son listas distintas** (`reciprocal_rank` vs `mrr_at_5`); no mezclar sin etiquetar.
9. **Retrieval ≠ respuesta.** GTE recupera claramente mejor (+12 pp hit@10) pero empata en RAGAS de respuesta: el cuello de botella actual es la generación (modelos 3-4B), no el retrieval (§8, §12).
10. **Determinismo del grid:** prompt/temp/LLM no afectan retrieval y rr/g no afectan hit@10 → muchas "diferencias entre configs" son estructurales, no empíricas. Aprovecharlo: comparar solo lo comparable.

### 11.3 De la operación y los datos

11. **Interrupciones de Weaviate** (expiraciones de jobs y migraciones de nodo) rompieron combos a mitad de ejecución; la reparación con `RESUME=1` + dedup por `(combo, question_id)` recompone el grid, pero las filas reparadas se generaron en otra ventana temporal (varios días) que las originales. Al 22-11 quedan 1.836 filas GTE por reparar (54 combos rr1g1).
12. **Filas E5 antiguas dentro del CSV `fullgrid`** (de los primeros días del job): cualquier agregación por embedding debe excluirlas o los conteos se contaminan (§1).
13. **Preferencia de dedup por fila sin error**: ante dúo error/ok gana ok, correcto, pero la "misma" pregunta respondida en días distintos no es idéntica si cambió algo del entorno (juez, Weaviate); no hay marca temporal por fila para auditarlo.
14. **Reproducibilidad parcial:** el trabajo de 2026 está mayormente sin commits en el repo; los snapshots de análisis viven en `/tmp` (no duraderos) y los números dependen de la fecha del snapshot.

### 11.4 Del alcance del sistema

15. **Route B es determinista (reglas), no aprendido**: su cobertura la define el planner; preguntas geo no previstas caen al fallback vectorial. Además, el resolver de superlativos de fecha usa `bp_max` global (no por periodo) y la región "peninsular" queda sin resolver (ver `docs/probe-neolitico-peninsular-20261027.md`).
16. **Cross-lingual limitado:** los enunciados FR/PT muestran degradación real (q21 0,334); el corpus y el embedding son multilingües pero no se evaluó traducción de consulta.
17. **Validez externa limitada:** resultados en A100 de Finisterrae3, GGUF cuantizados (Q8_0), Ollama como runtime; no extrapolables sin más a otros runtimes o hardware.
18. **El juez no es ground truth:** answer_correctness ≈ 0,39 no significa "39 % de respuestas correctas" en absoluto; significa eso *según el criterio del juez 4B contra un gold estructurado*.

## 12. Recomendación de configuración (estado actual)

| Componente | Recomendación | Fundamento |
|---|---|---|
| Embedding | **GTE (`gte-multilingual-base`)** | +11,8 pp hit@10 sobre E5 en todas las estrategias |
| Estrategia | **`geo_route`** con fallback vectorial | hit 0,882 global; 1,000 en sus 10 preguntas |
| LLM | **Qwen3-4B-Instruct-2507** | mejor answer_correctness (0,391); Phi descartado |
| Prompt | `zero_shot` o `one_shot` | few_shot −11 pp global |
| Temperatura | 0.5 (da igual) | sin efecto |
| Reranking | opcional; solo si importa el top-5 | +3 a +6 pp hit@5; MRR@5 neutro o negativo |
| Grafo biblio | opcional | sin efecto en retrieval; valor narrativo/contextual |

### Cómo se atacaría el cuello de botella de generación

GTE ya trae el mejor contexto que puede traer (hit@5 0,824 con geo_route); a partir de ahí el límite es el LLM. Opciones ordenadas por coste/beneficio:

| Opción | Qué ganaría | Coste/riesgo |
|---|---|---|
| **1. Cambiar de LLM (la más directa)** — probar Qwen3-8B/14B, Gemma-3-12B o Llama-3.1-8B en la config ganadora | Más capacidad de lectura y síntesis; probable salto en answer_correctness (el salto Phi→Qwen de 3B→4B ya fue +10 pp) | 1 combo × 34 preguntas ≈ horas de A100, no días. **Barato: solo la config ganadora, no la rejilla entera** |
| **2. Instrucciones de grounding más fuertes** — "responde SOLO con el contexto", "cita el yacimiento", "si no está, dilo" | Menos alucinación → sube faithfulness y answer_correctness | Solo cambiar `data/prompts.json`; re-ejecutar ~decenas de combos |
| **3. Presentar mejor la evidencia** — deduplicar chunks, poner el mejor primero (lost-in-the-middle), añadir metadatos (yacimiento, periodo, dataciones C14) como cabecera | El modelo lee mejor lo mismo | Modificación mediana en `run_bridge.py`; sin GPU extra |
| **4. Mejorar el juez, no el sistema** — re-juzgar la config ganadora con el juez 14B | Aclara cuánto del 0,39 es techo del juez 4B vs fallo real | Pasada `*_ragas_repaired.csv` ya acordada |
| **4b. Re-juzgar con juez de otra familia (cross-judge)** — reevaluar las filas de generador Qwen con un juez NO-Qwen (p. ej. Llama-3.1-8B-Instruct) | Cuantifica directamente el sesgo de auto-preferencia: mismas filas, dos jueces, la diferencia ≈ magnitud del sesgo (Panickssery et al. 2024) | Mismo coste que la pasada de reparación; salida `*_ragas_crossjudge.csv`; **desbloquea la recomendación de LLM** (hoy indistinguible Qwen vs Llama) |
| **5. Fine-tuning ligero (LoRA) del 3-4B** en QA arqueológica | Posible salto real en dominio | Semanas de trabajo; requiere dataset QA; solo si 1-4 no bastan |

**Nota honesta:** la comparación Phi (0,277) → Qwen3-4B (0,391) demuestra que el modelo de generación sí mueve la aguja (+11 pp con el mismo retrieval). Por eso la opción 1 es la primera apuesta razonable: mismo contexto, modelo más capaz, experimento de horas.

**Rejilla cerrada (02-12-2026):** los 4 shards completos con 0 errores. Pendientes ya solo de valoración, no de datos: (a) pasada **cross-judge** para cuantificar el sesgo de auto-preferencia del juez en las filas de generador Qwen (§11.1-5b, §12-4b); (b) pasada `*_ragas_repaired.csv` con juez con más tokens para las métricas con parseo fallido (cobertura 72-93 %).

## 13. Glosario / aclaraciones metodológicas

### Grounding (anclar la respuesta a la evidencia)

El LLM tiene dos fuentes para responder: el **contexto** que le pasamos (los 5 chunks) y su **conocimiento paramétrico** (lo aprendido en preentrenamiento). Un modelo pequeño mezcla las dos sin que se lo pidan: inventa dataciones plausibles o ignora el contexto porque "ya sabe". **Grounding** es la instrucción que cierra esa puerta:

> *"Responde ÚNICAMENTE con información presente en el contexto. Cita el yacimiento de procedencia de cada dato. Si el contexto no contiene la respuesta, di 'no hay información suficiente'."*

Se mide sobre todo en `faithfulness` (¿lo dicho viene del contexto?). En arqueología es imprescindible: una respuesta "plausible pero no verificable" es inutilizable.

### Presentar mejor la evidencia y dedup de chunks

Dos problemas de *cómo* llega el contexto al LLM, no de *qué* llega:

- **Dedup de chunks:** con chunking 800/50, dos chunks del mismo PDF comparten texto por el solape de ventana. Con `cap_per_file=3`, un mismo PDF puede ocupar 3 de los 5 huecos del contexto con contenido casi repetido: el modelo gasta la mayor parte de su atención leyendo lo mismo. Dedup = detectar chunks del mismo fichero con solape alto y quedarse con uno (o fusionarlos), liberando hueco para evidencia de OTRO documento.
- **Orden y metadatos:** los LLM atienden más al principio y al final del contexto ("lost in the middle"); el mejor chunk en posición 3 de 5 se diluye. Y un chunk crudo obliga a adivinar de qué yacimiento/periodo habla; una cabecera `[Yacimiento | Periodo | C14]` se lo ahorra.

Ninguna cambia el retrieval: es ingeniería de presentación, barata y medible con la misma rejilla.

### Cómo mirar los 10 candidatos de una pregunta (sin lanzar ningún job)

Las columnas `candidate_filenames` y `yacimiento_ids` de cada fila del CSV guardan el top-10 real que recibió esa pregunta:

```python
import csv
r = next(r for r in csv.DictReader(open('data/results/<csv>.csv'))
         if r['question_id'] == '33' and r['strategy'] == 'vector'
         and r['use_rerank'] == 'False' and r['graph_context'] == 'False')
print(r['candidate_filenames'].split(';'))   # top-10 en orden
```

Así se resolvió la anomalía de §6: comparar ese top-10 entre GTE y E5 para q20/q33, y contra los `gold_docs` de `data/eval_gold_labels.py`.

### Gold como conjunto de documentos (qué ya existe y qué falta)

- **Lo que ya existe:** el gold de las preguntas complejas **ya es multi-documento** (`gold_docs` en `data/eval_gold_labels.py`): q21 tiene 4 PDFs, q25 y q29 tienen 4, q5 tiene 6, q33 tiene 10 yacimientos + el fichero C14. `hit@10` cuenta acierto si **cualquiera** de ellos entra en el top-10. Por eso "gold como conjunto" ya está implementado — lo que falla en q21/q24/q25/q29 es que **ninguno** de sus 2-6 docs llega al top-10 (fallo real de retrieval), y a la vez el corpus contiene documentos válidos adicionales que **no están etiquetados** como gold (ahí sí hay margen de auditoría).
- **Lo que falta:** una capa de medición **statement-level** para las preguntas de síntesis (abajo).

### Evaluación statement-level (y su respaldo bibliográfico)

En vez de medir "¿vino el documento correcto?" (document-level), se descompone la **respuesta de referencia en afirmaciones atómicas** y se mide cuántas quedan soportadas por el contexto recuperado o por la respuesta generada:

> Respuesta de referencia q29 → { S1: "la caza de ciervo fue central en el Levante…", S2: "la introducción de ovicápridos marca la neolitización…", … }
> → ¿El contexto recuperado contiene evidencia para S1? ¿Para S2? → recall por statement.

Es un enfoque establecido en la literatura, no un invento nuestro:

- **FActScore** — Min et al., *"FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation"*, EMNLP 2023 (arXiv:2305.14251): descompone la generación en hechos atómicos y mide el % soportado por una fuente fiable.
- **QAGS** — Wang et al., 2020 (EMNLP Findings; arXiv:2010.03238): faithfulness vía alineación de afirmaciones entre respuesta y documentos fuente.
- **RAGAS** — Es et al., 2023 (arXiv:2309.15217).
- Línea emparentada: **FEVER** (Thorne et al., 2018), verificación de claims contra evidencia recuperada.

#### Importante: RAGAS ya mide statement-level (corrección a este documento)

Verificado en la documentación de RAGAS (vibrantlabsai/ragas, métricas `faithfulness` y `LLMContextRecall`), el framework ya hace statement-level **en las dos direcciones**:

| Métrica RAGAS | Descomposición | Compara |
|---|---|---|
| `context_recall` | el **gold** en claims | ¿qué % de las afirmaciones de la referencia cubre el **contexto recuperado**? |
| `faithfulness` | la **respuesta** en claims | ¿qué % de las afirmaciones del modelo son inferibles del **contexto**? |

Consecuencia: **no falta el concepto ni hay que "añadirlo"** — ya está en nuestro grid. Lo que sí falta, y es lo único defendible de la recomendación:

1. **Cobertura completa y sin juez.** Ambas métricas pasan por un LLM juez (prompt NLI statement-por-statement): con el juez 4B falla el parseo en el 12-28 % de las filas, y los fallos no son aleatorios (se concentran en respuestas largas/verbose). Una **lista determinista de afirmaciones** (5-10 statements curados a mano por pregunta compleja, matcheados por similitud semántica contra el contexto, sin juez) da 100 % de cobertura y reproducibilidad exacta — complementa a RAGAS donde RAGAS no llega, no lo sustituye.
2. **Elección de métrica principal.** Para las preguntas complejas, la cifra que debe encabezar cualquier tabla es `context_recall` (statement-level), no `hit@10` (document-level). Para las `simple` sigue mandando el document-level: hay un dato único y un gold claro.
3. **Posición, no solo cobertura.** El statement-level de RAGAS es cobertura de conjunto (binario por claim); no dice en qué posición del ranking llegó la evidencia. Para eso sigue existiendo el document-level con MRR — se complementan, no compiten.

Aplicación concreta: para las 4 preguntas `compleja`, curar 5-10 afirmaciones de su `ground_truth` y computar cobertura determinista por estrategia, junto al `context_recall` de RAGAS como contraste con juez. Para las `simple`, document-level.

## 14. Justificación bibliográfica de hit@k y MRR como métricas

Por qué nuestro par de métricas (hit@k + MRR@k) es la elección estándar y defendible en la memoria:

| Nuestra métrica | Precedente | Referencia |
|---|---|---|
| `hit@10` (gold en top-10) | **Top-k accuracy** del recuperador: "¿está el passage correcto entre los k primeros?" — la métrica estándar para retrievers que alimentan QA open-domain (DPR la reporta a Top-1/5/20/100; nosotros a 10 y 5) | Karpukhin et al. 2020, *Dense Passage Retrieval for Open-Domain Question Answering*, EMNLP 2020 (arXiv:2004.04906) |
| `reciprocal_rank` → **MRR@10** | Métrica **oficial del leaderboard MS MARCO Passage** y del TREC Deep Learning Track — el benchmark de referencia en ranking de pasajes | Bajaj et al. 2016, *MS MARCO: A Human Generated MAchine Reading COmprehension Dataset* (arXiv:1611.09268); Craswell et al. 2021, *Overview of the TREC 2020 Deep Learning Track* (arXiv:2102.07662) |
| MRR como métrica de QA (origen) | Introducida en la primera evaluación a gran escala de sistemas QA (TREC-8, 1999); el propio informe justifica que "está estrechamente relacionada con la average precision usada en document retrieval" y captura la posición de la primera respuesta correcta | Voorhees & Tice, *The TREC-8 Question Answering Track*, LREC 2000 / NIST 1999 |
| `hit@5`/`MRR@5` sobre el contexto del generador | El retriever se evalúa sobre los k documentos que realmente alimentan al generador (CONTEXT_K=5), análogo a cómo RAG alimenta al LLM con k=5 chunks | Lewis et al. 2020, *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, NeurIPS 2020 (arXiv:2005.11401) |

**Argumento de diseño (para redactar en la memoria):** hit@k y MRR son complementarios, no redundantes. `hit@k` es la medida de éxito binario ("¿el sistema encuentra el dato?") — análogo a recall@k en IR, sensible a la cobertura. `MRR` es sensible a la **posición**: dos sistemas pueden empatar en hit y diferir en si el gold aparece en posición 1 o 10 — MRR lo captura (y, como señala Voorhees, se relaciona con la average precision). Este par es exactamente el usado por el estándar de la comunidad (DPR para top-k, MS MARCO/TREC-DL para MRR@10), lo que hace los resultados comparables con la literatura de RAG.

**Detalle útil para la memoria:** nuestro `CONTEXT_K=5` coincide con el k=5 con el que RAG (Lewis et al., 2020) alimenta al generador en su configuración base. Puede afirmarse directamente: *"el tamaño de contexto del generador (k=5) sigue la configuración de RAG (Lewis et al., 2020)"*, con lo que la evaluación sobre `hit@5`/`MRR@5` queda alineada con el diseño del paper de referencia del área.

**Nota honesta para la memoria:** ambas métricas asumen gold document-level (una etiqueta por pregunta); sus límites con preguntas de síntesis se discuten en §9 y §13.
