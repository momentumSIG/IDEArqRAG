# Análisis preliminar GTE × Phi-4-mini

**Fecha:** 2026-10-27  
**Fuente:** `data/results/bridge_3emb_full_fullgrid_20261026_124858.csv`  
**Corte:** datos disponibles mientras el job `10990562` sigue en ejecución.

## 1. Alcance de este análisis

Este documento analiza únicamente las filas ya completadas de:

- **Embedding:** `gte-multilingual-base`
- **LLM:** `Phi-4-mini`
- **Rerank:** `off`
- **Grafo:** `off`
- **`cap_per_file`:** 3
- **Preguntas:** 34
- **Combos:** 63
- **Filas:** 2.142

No incluye todavía `rerank on` ni `graph on` para esta pareja. Es un análisis **parcial y preliminar**, no el resultado final del grid.

## 2. Protocolo

- Retrieval vectorial, híbrido y multiquery.
- `cap_per_file=3` aplicado antes del corte a contexto.
- Métricas de retrieval:
  - `hit@10` y `MRR@10` sobre la lista de candidatos.
  - `hit@5` y `MRR@5` sobre los documentos que recibe el generador.
- Juez RAGAS: `Qwen3-4B-Instruct-2507 Q8_0`.
- `RAGAS_JUDGE_NUM_PREDICT=2048`.
- Una fila con error de timeout en `mq_vector`, pregunta 2.

## 3. Resultado global

| Métrica | Valor | n |
|---|---:|---:|
| hit@10 | **0,6345** | 2.142 |
| MRR@10 | **0,4581** | 2.142 |
| hit@5 | **0,5714** | 2.142 |
| MRR@5 | **0,4497** | 2.142 |
| faithfulness | 0,3340 | 2.069 |
| context_precision | 0,6699 | 2.141 |
| context_recall | 0,3220 | 2.038 |
| answer_correctness | 0,2769 | 1.842 |

RAGAS está incompleto: `answer_correctness` solo cubre el **86%** de las filas. Las métricas de retrieval sí están completas.

## 4. Resultados por estrategia

| Estrategia | hit@10 | MRR@10 | hit@5 | answer_correctness (n) |
|---|---:|---:|---:|---:|
| `geo_route` global | **0,8824** | **0,6525** | **0,8235** | 0,2940 (254) |
| `hybrid_0.7` | **0,6765** | 0,4593 | 0,5588 | 0,2587 (262) |
| `vector` | 0,6471 | 0,4442 | 0,5588 | 0,2785 (260) |
| `mq_hybrid_0.5` | 0,6046 | **0,4646** | **0,5686** | 0,2769 (267) |
| `mq_vector` | 0,6013 | 0,4332 | 0,5196 | 0,2743 (261) |
| `hybrid_0.5` | 0,5882 | 0,4086 | 0,5588 | 0,2871 (268) |
| `hybrid_0.3` | 0,4412 | 0,3444 | 0,4118 | 0,2690 (270) |

Lectura:

- **`hybrid_0.7`** es la mejor estrategia no-geo por `hit@10`: 0,6765 frente a 0,6471 de `vector`.
- **`mq_hybrid_0.5`** tiene el mejor `MRR@10` no-geo: 0,4646, ligeramente por encima de `hybrid_0.7`.
- `mq_vector` no mejora a `vector` en `hit@10`; queda por debajo.
- `hybrid_0.3` es claramente la peor: demasiado peso léxico.
- Las diferencias son pequeñas con 34 preguntas; no son concluyentes por sí solas.

## 5. Route B: el dato global está mezclado

`geo_route` no usa Route B en todas las preguntas. Cuando Route B no aplica, cae a vector.

- **90 filas / 10 preguntas** usaron Route B.
- **216 filas / 24 preguntas** usaron el fallback vectorial.

### 5.1 Route B frente a vector en las mismas preguntas

| Métrica | Route B | Vector en las mismas preguntas | Diferencia |
|---|---:|---:|---:|
| hit@10 | **1,000** | 0,200 | +0,800 |
| MRR@10 | **0,825** | 0,117 | +0,708 |
| hit@5 | **1,000** | 0,100 | +0,900 |
| MRR@5 | **0,825** | 0,100 | +0,725 |
| context_precision | 0,465 | 0,362 | +0,103 |
| context_recall | 0,156 | 0,063 | +0,093 |
| answer_correctness | 0,245 | 0,184 | +0,061 |
| faithfulness | 0,309 | 0,371 | -0,062 |

Preguntas donde se activó Route B: **2, 4, 5, 6, 7, 8, 19, 20, 33 y 34**.

Route B encuentra el gold en el top-10 en **todas** las filas de esas 10 preguntas. Es una señal muy fuerte, pero es exactamente el caso para el que fue diseñado; no implica que ayude en las otras 24.

### 5.2 Fallback de `geo_route`

En las 24 preguntas restantes, `geo_route` funciona como vector:

| Métrica | Valor |
|---|---:|
| hit@10 | 0,8333 |
| MRR@10 | 0,5807 |
| hit@5 | 0,7500 |
| answer_correctness | 0,3165 |

Por eso el 0,8824 global de `geo_route` **no se puede comparar directamente** con `vector` ni con las demás estrategias.

## 6. Prompt y temperatura

Las diferencias son mínimas.

### Prompt

| Prompt | hit@10 | MRR@10 | hit@5 | MRR@5 |
|---|---:|---:|---:|---:|
| zero_shot | 0,6373 | 0,4592 | 0,5700 | 0,4502 |
| one_shot | 0,6359 | 0,4602 | 0,5728 | 0,4518 |
| few_shot | 0,6303 | 0,4550 | 0,5714 | 0,4472 |

### Temperatura

| Temperatura | hit@10 | MRR@10 | hit@5 | MRR@5 |
|---|---:|---:|---:|---:|
| 0.3 | 0,6331 | 0,4577 | 0,5686 | 0,4492 |
| 0.5 | 0,6345 | 0,4578 | 0,5756 | 0,4499 |
| 0.7 | 0,6359 | 0,4589 | 0,5700 | 0,4501 |

No hay señal útil para elegir prompt o temperatura con estos datos.

## 7. Preguntas simples frente a complejas

| Tipo | hit@10 | MRR@10 | hit@5 | MRR@5 |
|---|---:|---:|---:|---:|
| simple | **0,7806** | **0,6467** | 0,7404 | 0,6410 |
| compleja | **0,4883** | **0,2696** | 0,4024 | 0,2585 |

El cuello de botella está en las preguntas complejas, no en el prompt.

## 8. Efecto de `cap_per_file=3`

El cap está funcionando, pero cambia la interpretación de `hit@10`.

- Solo **1.233/2.142 filas** tienen 10 candidatos.
- Hay filas con 3, 4, 5, 6, 7, 8 o 9 candidatos.
- También hay 72 filas con 11 candidatos, procedentes de Route B.

Por tanto, `hit@10` se calcula sobre listas ya recortadas por el cap, no sobre 10 candidatos reales. **No es directamente comparable** con el bridge anterior sin cap.

## 9. RAGAS

- `faithfulness`: 0,3340 (n=2.069)
- `context_precision`: 0,6699 (n=2.141)
- `context_recall`: 0,3220 (n=2.038)
- `answer_correctness`: 0,2769 (n=1.842)

La cobertura incompleta de RAGAS impide conclusiones fuertes sobre calidad de respuesta. El retrieval sí está completo.

## 10. Error observado

Un error de timeout:

- Combo: `bridge|gte-multilingual-base|Phi-4-mini|one_shot|t0.5|mq_vector|rr0|g0`
- Pregunta: 2
- Error: `timed out waiting for llama-server to start (status code: 500)`

## 11. Conclusiones preliminares

1. **GTE × Phi** funciona y guarda datos correctamente.
2. **Route B** es muy prometedor en las preguntas geo: 100% `hit@10` y `hit@5` en las 10 preguntas donde aplica.
3. Fuera de geo, **`hybrid_0.7`** es la mejor por `hit@10` y **`mq_hybrid_0.5`** por `MRR@10`.
4. **`mq_vector` no aporta** sobre `vector` en esta muestra.
5. **Prompt y temperatura casi no influyen**.
6. Las preguntas **complejas** son el problema principal.
7. RAGAS está incompleto y el `cap_per_file` cambia la lectura de `hit@10`.

## 12. Pendiente

- Completar `rerank on` y `graph on` para GTE × Phi.
- Repetir el análisis cuando el job avance.
- Comparar con E5 × Phi y E5 × Qwen.
- No sacar conclusiones definitivas hasta tener el grid completo y RAGAS con cobertura suficiente.

---

**Estado:** análisis preliminar, no definitivo.
