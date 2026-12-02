# Guion para exposición de 15 minutos
## “Descubriendo el pasado con inteligencia artificial: un sistema RAG para datos arqueológicos”

**Público:** especialistas en SIG / humanidades digitales, **no** especialistas en IA ni RAG.  
**Duración objetivo:** 15 minutos.  
**Presentación:** `RAG_BADDO_v1.pdf` (26 diapositivas).

---

## Enfoque para este público

No hay que explicar qué es una IDE, un GeoJSON, un buffer o un join espacial: **lo saben**.  
Hay que explicar qué aporta la IA, qué es RAG y por qué un SIG + un LLM no basta.

**Analogía central:**

> Un LLM sin RAG es como un SIG sin capas: puede generar texto, pero no consultar los datos.  
> RAG le da las capas y la consulta; el LLM solo redacta.

---

## Ajustes rápidos para las primeras diapositivas (1–7)

1. **No expliques qué es una IDE.**  
   Di directamente:
   > “No os voy a contar qué es IDEArq; lo importante es que tenemos datos arqueológicos georreferenciados y una capa GeoJSON con 4.478 yacimientos.”

2. **No enumeres los tres conjuntos de datos como si fuera un catálogo.**  
   Di:
   > “Tenemos C14, pintura rupestre e isótopos. Para este trabajo, lo importante es la tabla de 13.683 dataciones y la capa GeoJSON.”

3. **Explica la alucinación con una analogía SIG.**
   > “Pedirle a un LLM que calcule una distancia es como pedirle a alguien que dibuje un buffer de memoria: puede hacer un dibujo plausible, pero no ha ejecutado la geometría.”

**Frase-puente al terminar la diapositiva 7:**

> “El problema no es que el LLM sea malo. El problema es que le estamos pidiendo una consulta espacial a un generador de texto.”

---

# Guion desde la diapositiva 8

## Diapositiva 8 — Arquitectura del sistema
**Tiempo: 30 s**

> “El sistema tiene dos partes: una fase de indexación, que es un ETL, y una fase de consulta, que es donde entra el LLM.”

> “En la indexación cargamos PDFs, tabla C14 y GeoJSON, los troceamos y los convertimos en vectores. En la consulta recuperamos los fragmentos relevantes y el modelo redacta con ellos.”

---

## Diapositiva 9 — Indexación
**Tiempo: 20 s**

> “La indexación es el trabajo sucio: pasar de documentos y capas a un índice que se pueda consultar.”

> “Es el equivalente a preparar un corpus y una capa: si el índice está mal, la consulta no funciona, por muy buen modelo que tengamos.”

---

## Diapositiva 10 — Carga de datos
**Tiempo: 40 s**

> “Cargamos 525 artículos de IDEArq, en cinco idiomas, más una tabla de 13.683 dataciones de C14 y una capa GeoJSON de 4.478 yacimientos.”

> “Ese GeoJSON es la clave para las preguntas espaciales. No es un artículo: es una capa con coordenadas y atributos.”

> “El reto es que el sistema tiene que convivir con dos mundos: texto no estructurado y datos geográficos estructurados.”

---

## Diapositiva 11 — División en chunks
**Tiempo: 35 s**

> “Los artículos se dividen en fragmentos de unos 800 caracteres, con 50 de solapamiento.”

> “Es como pasar de un libro a fichas de lectura. El modelo no puede leer 20 páginas en cada consulta; necesita fichas pequeñas, pero con contexto suficiente.”

> “El equilibrio es el de siempre: fichas grandes dan contexto pero meten ruido; fichas pequeñas son precisas pero pierden ideas.”

---

## Diapositiva 12 — Embeddings
**Tiempo: 40 s**

> “Cada fragmento se convierte en un vector. No es una coordenada geográfica: es una coordenada de significado.”

> “Es un índice semántico. Igual que un índice espacial organiza geometrías por proximidad, esto organiza textos por significado.”

> “Dos textos que hablan de lo mismo quedan cerca aunque usen palabras distintas. Usamos GTE y E5, multilingües, y Weaviate como base vectorial.”

---

## Diapositiva 13 — Recuperación y generación
**Tiempo: 40 s**

> “En la consulta, la pregunta se convierte en vector y se buscan los fragmentos más parecidos. Esos fragmentos son el contexto que recibe el LLM.”

> “El LLM no responde de memoria: responde mirando el contexto. Eso es RAG: recuperar primero, generar después.”

> “Usamos modelos pequeños y abiertos: Phi-4-mini, Qwen3-4B y Llama-3.2-3B.”

---

## Diapositiva 14 — Limitaciones del sistema actual
**Tiempo: 50 s**

> “La primera versión tenía tres problemas, y los tres son muy familiares para un SIG.”

> “Primero: el dato existía, pero no llegaba al contexto. El modelo decía ‘no hay información suficiente’ aunque la respuesta estuviera en el corpus.”

> “Segundo: las preguntas espaciales. Le pedíamos al LLM que calculara distancias, radios o yacimientos cercanos. Y las inventaba. Es como pedirle a un generador de texto que ejecute un buffer: puede escribir algo plausible, pero no ha calculado la geometría.”

> “Tercero: la búsqueda vectorial trata los PDFs y el GeoJSON como si fueran lo mismo. Y hay 53.758 chunks de PDF frente a 4.478 registros geográficos. Los PDFs desplazan al GeoJSON.”

---

## Diapositiva 15 — Nueva arquitectura: un router, dos rutas
**Tiempo: 50 s**

> “La solución no fue un modelo más grande. Fue separar tipos de pregunta.”

> “Añadimos un router determinista: reglas escritas en código que deciden si la pregunta es documental o espacial. No decide un LLM; decide el código.”

> “Si es documental, va por RAG: búsqueda vectorial, híbrida o multiquery, con grafo bibliográfico y reranking.”

> “Si es espacial —radio, distancia, región, fecha—, va por la ruta espacial: consulta directamente el GeoJSON y devuelve listas, distancias o cronologías.”

> “Para un SIG, la idea es conocida: no usas el mismo operador para un buffer, un join o una consulta de atributos. Pues aquí igual.”

---

## Diapositiva 16 — Consulta: Segunda Edad del Hierro en León
**Tiempo: 45 s**

> “Probamos ‘Principales yacimientos de la Segunda Edad del Hierro en la provincia de León’.”

> “La búsqueda vectorial fue la mejor: recuperó diez yacimientos, con Lancia, Valencia de Don Juan, Castroventosa…”

> “Multiquery híbrida con reranking mejoró respecto a su versión sin reranking, pero no superó al vector. Y con Llama, el reranking empeoró y el modelo terminó inventando distancias que el contexto no permitía calcular.”

> “La lección: añadir herramientas no siempre mejora el resultado. Como en SIG, la herramienta correcta depende de la pregunta.”

---

## Diapositiva 17 — Grafo bibliográfico
**Tiempo: 40 s**

> “Otra fuente son los metadatos bibliográficos: título, autores, año, relaciones entre publicaciones.”

> “Los pasamos a RDF y los consultamos con SPARQL. Es el equivalente a un catálogo de biblioteca: no te da el texto completo, pero te dice quién escribió qué y cuándo.”

> “Eso permite responder preguntas de autoría o fecha con citas trazables.”

---

## Diapositiva 18 — Grafo bibliográfico: visual
**Tiempo: 15 s**

> “Aquí vemos el grafo. Lo importante no es cada nodo, sino que las relaciones son explícitas y consultables.”

---

## Diapositiva 19 — Ruta espacial
**Tiempo: 45 s**

> “La ruta espacial es el cambio más importante.”

> “Antes, el LLM intentaba calcular distancias a mano. Y las calculaba mal. Además, los PDFs pesaban más que el GeoJSON, así que la capa espacial ni siquiera llegaba al contexto.”

> “Ahora, cuando la pregunta es espacial, el sistema hace una consulta estructurada sobre el GeoJSON: filtra por radio, distancia, región o fecha.”

> “El LLM no calcula. El LLM redacta lo que ha calculado el sistema. Es la separación entre cálculo y lenguaje.”

---

## Diapositiva 20 — Antes y después: Q1, radio de 30 km de Jaén
**Tiempo: 40 s**

> “Ejemplo: ‘¿Qué yacimientos hay en un radio de 30 km de Jaén?’”

> “Antes respondía con dos yacimientos y decía que no había información suficiente. Es decir: respondía, pero mal e incompleto.”

> “Después devuelve los diez, con distancia: desde Marroquíes Bajos a 2 km hasta Cerro de los Vientos a 28,1 km.”

> “No es que el LLM se haya vuelto más listo. Es que ahora tiene la consulta espacial hecha.”

---

## Diapositiva 21 — Antes y después: Q2, radio de 20 km de Ca Na Costa
**Tiempo: 30 s**

> “Otro caso: ‘¿Qué yacimientos hay en un radio de 20 km de Ca Na Costa?’”

> “Antes: ‘no hay información suficiente’. Después: Cap de Barbaria II a 8,9 km, Sa Cala a 9,8 km y Can Sergent I a 18,9 km.”

> “El dato estaba en el GeoJSON; el problema era que la búsqueda vectorial no lo ponía delante del modelo.”

---

## Diapositiva 22 — Agente espacial
**Tiempo: 45 s**

> “La ruta espacial resuelve consultas sobre nuestra capa. Pero hay preguntas que necesitan geometría externa: por ejemplo, la capital de provincia más cercana a un yacimiento.”

> “Para eso tenemos un agente espacial. No es un LLM que calcula: es un LLM que elige una herramienta.”

> “Descargamos una vez el gazetteer del IGN y las provincias. En ejecución, un CLI de Python calcula con geopandas y shapely. El LLM elige el comando y explica el resultado.”

> “Mostramos comando y JSON: el cálculo se puede auditar.”

---

## Diapositiva 23 — Agente: capital más cercana
**Tiempo: 30 s**

> “Ejemplo: ‘¿Cuál es la capital de provincia más cercana a Eras del Alcázar?’”

> “El programa calcula: Jaén, a 46,267 km. El LLM no inventa la cifra; la calcula Python. El LLM solo la redacta.”

> “Es la misma lógica que en SIG: el cálculo es determinista; la explicación es otra capa.”

---

## Diapositiva 24 — Agente: agregación
**Tiempo: 30 s**

> “Y puede hacer agregaciones: ‘¿Cuántos yacimientos únicos están a menos de 5 km de su capital de provincia más cercana?’”

> “Respuesta: 57 yacimientos. La ruta espacial normal no resuelve esto porque necesita el vecino más cercano de cada yacimiento. El agente sí.”

> “El método es explícito: nearest, deduplicación y filtro de distancia.”

---

## Diapositiva 25 — Conclusiones
**Tiempo: 50 s**

> “Cinco ideas.”

> “Primera: la recuperación vectorial no sirve para todo. Los PDFs pesan más que el GeoJSON; las preguntas espaciales necesitan una ruta propia.”

> “Segunda: la ruta espacial convierte preguntas espaciales en evidencia verificable. Con reglas explícitas, no con un modelo opaco.”

> “Tercera: recuperar bien no implica responder bien. El siguiente cuello de botella es la generación: el LLM tiene que saber usar listas, distancias y cronologías.”

> “Cuarta: ruta espacial y agente se complementan. Una responde con el corpus; el otro resuelve geometría ad hoc.”

> “Quinta: más componentes no significa mejores resultados. El reranking solo ayudó a variantes que partían peor; no superó al vector. Es un resultado negativo, pero útil.”

---

## Diapositiva 26 — Gracias
**Tiempo: 10 s**

> “Gracias. Estaré encantada de responder preguntas.”

---

# Consejos para este público

- **No expliques SIG.** Explica IA.
- Usa términos que ya conocen: capa, GeoJSON, buffer, join, gazetteer, CRS, nearest.
- Traduce la IA a operaciones SIG:
  - embedding = índice semántico;
  - RAG = dar contexto al generador;
  - router = elegir el operador adecuado;
  - agente = CLI + LLM que elige el comando.
- **No entres en GraphQL, RDF ni MRR** salvo que pregunten.
- La frase que debe quedar:
  > “No le pedimos al LLM que calcule geometría; le damos la geometría ya calculada y le pedimos que la explique.”

---

# Posibles preguntas

**¿Por qué no usar una base de datos espacial directamente?**  
Porque muchas preguntas son documentales y necesitan texto. El sistema híbrido usa la herramienta adecuada según la pregunta.

**¿Por qué no un LLM más grande?**  
Porque el problema era la recuperación y el cálculo, no el tamaño del modelo.

**¿La ruta espacial sustituye al SIG?**  
No. Usa los datos SIG; el LLM solo interpreta y redacta.

**¿El agente puede equivocarse?**  
El cálculo de Python es verificable; la redacción puede fallar. Por eso mostramos comando y JSON.

**¿Qué falta?**  
Mejorar la generación, la interpretación de fechas y la cobertura de preguntas complejas.

---

## Nota de cierre

La idea central para el público SIG:

> **El LLM no sustituye al SIG. El LLM es la capa de lenguaje; el SIG sigue haciendo el cálculo.**
