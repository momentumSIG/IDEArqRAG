# Probe: fechas más antiguas del Neolítico Peninsular

**Fecha:** 2026-10-27  
**Modo:** retrieval/planning, **sin evaluación RAGAS**  
**Colección:** `IdearqGTE_800_50_v2`  
**Pregunta:** *¿cuáles son las fechas más antiguas del Neolítico Peninsular?*

> Limitación del probe: se ejecutó contra Weaviate en login y se validaron el plan y los documentos estructurados. La pata vectorial de PDFs no se considera válida porque el embedder real no se cargó en login; el contexto de PDFs es solo indicativo.

## 1. Plan generado por Route B

```json
{
  "kind": "superlative_date",
  "order": "bp_max:desc",
  "periodo": "epipaleolítico / mesolítico, neolítico",
  "region": null,
  "typo_cue": false,
  "megalith": false,
  "why": "superlative over dates",
  "unresolved_area": "peninsular"
}
```

## 2. Avisos

- `region not resolvable ('peninsular'): no region filter applied`
- El área `peninsular` no se resuelve contra la propiedad `region`.
- No se aplica filtro geográfico; por tanto, los registros **no quedan limitados** a la Península Ibérica.
- La pata de PDFs se truncó a 16.000 caracteres.

## 3. Top 10 documentos estructurados devueltos

| # | Yacimiento | `bp_max` | Periodo del registro |
|---:|---|---:|---|
| 1 | Cueva del Mirón | 48.200 | Paleolítico, Epipaleolítico/Mesolítico, Neolítico, Calcolítico, Edad del Bronce |
| 2 | La Carigüela | 45.200 | Epipaleolítico/Mesolítico, Neolítico |
| 3 | Cova de les Cendres | 31.080 | Paleolítico, Epipaleolítico/Mesolítico, Neolítico, Calcolítico, Edad del Bronce |
| 4 | Santimamiñe | 26.890 | Paleolítico, Epipaleolítico/Mesolítico, Neolítico, Calcolítico |
| 5 | Cueva de Nerja | 25.600 | Paleolítico, Epipaleolítico/Mesolítico, Neolítico, Calcolítico |
| 6 | Abrigo del Ángel 1 | 25.330 | Epipaleolítico/Mesolítico, Neolítico |
| 7 | Buraca Grande | 23.420 | Paleolítico, Epipaleolítico/Mesolítico, Neolítico |
| 8 | Abauntz | 21.600 | Paleolítico, Epipaleolítico/Mesolítico, Neolítico, Calcolítico |
| 9 | Ekain | 20.900 | Paleolítico, Epipaleolítico/Mesolítico, Neolítico |
| 10 | Coves de Santa Maira | 19.910 | Paleolítico, Epipaleolítico/Mesolítico, Neolítico |

## 4. Interpretación

El plan es sintácticamente correcto: detecta “más antiguas” como superlativo de fecha y ordena `bp_max` descendente.

Pero el resultado **no responde a “fechas del Neolítico”**:

- `bp_max` es la datación **máxima de todo el yacimiento**, no la máxima del Neolítico.
- Muchos yacimientos tienen varios periodos (`Paleolítico`, `Mesolítico`, `Neolítico`, etc.).
- El filtro `periodo` acepta el registro porque su cadena contiene `Neolítico`, pero luego se ordena por una fecha que puede pertenecer al Paleolítico.
- Por eso el top-1 es Cueva del Mirón con `bp_max=48.200`, claramente anterior al Neolítico.
- Además, `peninsular` no es una región del corpus; el área no se filtra y el contexto avisa de ello.

## 5. Relación con las fechas negativas

Esta pregunta **no contiene una fecha negativa explícita**. No ejercita el camino de `-1377±23`.

El camino de fecha negativa es otro:

- Pregunta 4: *¿Es correcta la datación -1377±23 para Valencina Cerro de la Cabeza Ladera Sur como la más reciente del área?*
- `plan_geo_query()` la clasifica como `lookup_by_date`.
- `DATE_IN_TEXT` captura `-1377±23`.
- El plan normaliza el signo con `abs()` y consulta `1377`.

Es decir, el signo negativo se normaliza a BP positivo en el **lookup por fecha**. El problema de esta pregunta nueva no es el signo: es que el superlativo por periodo usa `bp_max` global del yacimiento.

## 6. Conclusión

- El sistema **sí detecta** la intención de superlativo de fecha.
- El sistema **no puede responder correctamente** “fechas más antiguas del Neolítico” con el esquema actual, porque no tiene una fecha asociada al periodo Neolítico dentro de cada yacimiento.
- Hace falta una propiedad/consulta de fechas por periodo, o limitar el superlativo a yacimientos cuyo periodo sea exclusivamente neolítico, y aun así revisar si `bp_max` pertenece a ese periodo.
- El aviso de `peninsular` es correcto: no se está filtrando la Península; se está devolviendo un top global.

**No se generó respuesta con LLM ni se ejecutó RAGAS para este probe.**
