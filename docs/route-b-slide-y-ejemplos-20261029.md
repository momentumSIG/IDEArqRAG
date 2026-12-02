# Route B — texto para diapositiva y ejemplos

**Fecha:** 2026-10-29  
**Fuente:** `data/results/bridge_3emb_full_fullgrid_20261026_124858.csv`  
**Comparación:** GTE + Phi-4-mini, `rr0`, `g0`, 34 preguntas.

## Diapositiva 1 — Qué es Route B

**Route B: enrutado determinista para preguntas geoespaciales y agregadas**

- No usa un clasificador LLM ni un router semántico.
- Detecta reglas en el texto: periodo, región, fechas explícitas, superlativos, distancias, megalitismo y funerario.
- Lee el vocabulario real de Weaviate: `periodo`, `region`, `tipologia_crono`.
- Construye un filtro **GraphQL** sobre objetos `*.geojson`.
- Deduplica por `yacimiento_id`, ordena/agrupa y añade PDFs de apoyo.
- Aplica `cap_per_file=3`.
- Si no hay plan geo, cae a recuperación por embeddings: vector, híbrida o multiquery.
- El grafo bibliográfico es contexto adicional; no decide la ruta.

**Idea clave:** Route B no “entiende” la pregunta con un modelo; la clasifica con reglas auditables.

## Diapositiva 2 — Cómo decide

| Señal | Plan |
|---|---|
| Fecha explícita con `±` | `lookup_by_date` |
| “más antiguo / oldest / más altas” | `superlative_date` |
| “más lejos / más cerca / 30 km” | `superlative_space` |
| Periodo + “para cada / each region” | `group_by_region` |
| Ninguna señal | `None` → embeddings |

Ejemplo de filtro:

```graphql
where: {
  operator: And,
  operands: [
    {path: ["filename"], operator: Like, valueText: "*.geojson"},
    {path: ["bp_values"], operator: ContainsAny, valueNumber: [48200]}
  ]
}
```

## Diapositiva 3 — Antes / después de Route B

### Q33 — Yacimientos en un radio de 30 km de Jaén

**Antes, vector:**

> “...los yacimientos dentro de un radio de 30 km de la capital de Jaén son el yacimiento de Venta del Rapa y el yacimiento de Marroquíes Bajos... No hay información suficiente para identificar otros yacimientos dentro del radio especificado.”

**Después, Route B:**

> “El yacimiento más alejado... es el Cerro de los Vientos, en Baeza, a 28.1 km. Los otros yacimientos dentro de un radio de 30 km de Jaén son: Marroquíes Bajos (2.0 km), Cerro de la Horca (5.7 km), La Plaza de Armas (6.1 km), Grañena Baja (12.1 km), Polideportivo de Martos (17.1 km), Venta del Rapa (18.0 km), Venta del Llano (19.0 km), Cortijo de la Torre (24.5 km), Cortijo del Puerto (24.9 km), Cerro de los Vientos (28.1 km).”

**Resultado:** Route B recupera la lista completa; el vector solo encontraba dos y decía que no había información suficiente. `hit@10`: 1.0 vs 0.0.

### Q34 — Yacimientos en un radio de 20 km de Ca Na Costa

**Antes, vector:**

> “...no hay información suficiente en el contexto para proporcionar una lista de yacimientos en un radio de 20 km del yacimiento de Ca Na Costa.”

**Después, Route B:**

> “Cap de Barbaria II: 8.9 km. Sa Cala: 9.8 km. Can Sergent I: 18.9 km. Por tanto, los yacimientos en un radio de 20 km son Cap de Barbaria II, Sa Cala y Can Sergent I.”

**Resultado:** Route B responde con los tres yacimientos satélite. El gold incluye además Ca Na Costa a distancia 0. `hit@10`: 1.0 vs 0.0.

### Q8 — Dataciones más antiguas del megalitismo en el Sureste

**Antes, vector:**

> “No hay información suficiente en el contexto para proporcionar dataciones más antiguas para el megalitismo en la zona Sureste de la Península Ibérica.”

**Después, Route B:**

> “El inicio de la actividad funeraria en el Grupo Puchena ocurrió entre 3845-3550 cal BC (95% de probabilidad) y posiblemente entre 3730-3650 cal BC (68% de probabilidad). No hay diferencias cronológicas significativas entre los tipos de sepulturas...”

**Resultado:** Route B recupera y usa el dato correcto; el vector no lo encontraba. `hit@5`: 1.0 vs 0.0.

## Diapositiva 4 — Balance

- Route B se activó en **10 de las 34 preguntas**.
- En esas 10 preguntas, el retrieval de Route B dio:
  - `hit@10 = 1.00`
  - `hit@5 = 1.00`
  - `MRR@10 = 0.825`
- El vector en las mismas preguntas dio:
  - `hit@10 = 0.20`
  - `hit@5 = 0.10`
  - `MRR@10 = 0.117`

**Conclusión matizada:** Route B mejora mucho la **evidencia recuperada**, pero no garantiza que el LLM use bien esa evidencia. Las respuestas claramente mejores son Q33, Q34 y Q8. En Q4, Q5, Q6, Q7, Q19 y Q20 el retrieval mejora, pero la respuesta final sigue siendo incorrecta o incompleta.

## Nota metodológica

- Juez RAGAS: `Qwen3-4B-Instruct-2507`.
- `RAGAS_JUDGE_NUM_PREDICT=2048`.
- RAGAS tiene cobertura parcial por fallos de parseo del juez.
- `cap_per_file=3`.
- Esta comparación es preliminar y corresponde a GTE + Phi-4-mini, sin rerank y sin grafo.
