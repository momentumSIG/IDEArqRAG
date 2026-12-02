# Guion para exposición de 15 minutos — versión público general
## “Descubriendo el pasado con inteligencia artificial: un sistema RAG para datos arqueológicos”

**Público:** personas sin formación en IA ni RAG; pueden no ser especialistas en SIG.  
**Duración objetivo:** 15 minutos.  
**Presentación:** `RAG_BADDO_v1.pdf` (26 diapositivas).

> Esta es la versión anterior, pensada para público general.  
> La versión adaptada a especialistas SIG está en `docs/guion-15min-RAG_BADDO.md`.

---

## Ajustes para las primeras diapositivas (1–7)

1. **No leer los acrónimos.**  
   > “EXEA es el paraguas digital; IDEArq es el mapa interactivo donde están los datos arqueológicos.”

2. **No enumerar los tres conjuntos de datos como una lista.**  
   > “IDEArq publica dataciones de C14, pintura rupestre levantina y análisis de isótopos. Hoy nos centramos sobre todo en las dataciones.”

3. **Dar un ejemplo cotidiano de alucinación.**  
   > “Un modelo de lenguaje puede contestar con seguridad una fecha que no existe. No es que sea tonto: es que no tiene el dato delante.”

**Frase-puente al terminar la diapositiva 7:**

> “Entonces, si el problema no es el modelo sino que no tiene los datos, la pregunta es: ¿cómo le damos nuestros datos?”

---

# Guion desde la diapositiva 8

## Diapositiva 8 — Arquitectura del sistema
**Tiempo: 30 s**

> “El sistema tiene dos momentos. Primero, preparar la biblioteca: convertir nuestros documentos en algo que la máquina pueda buscar. Segundo, la consulta: el usuario pregunta, el sistema recupera los fragmentos relevantes y el modelo redacta una respuesta con esa evidencia.”

> “El modelo no se entrena con nuestros datos. Lo que hacemos es darle los documentos en el momento de responder.”

---

## Diapositiva 9 — Indexación
**Tiempo: 20 s**

> “La primera parte es la indexación. Es el trabajo previo: cargar los documentos, trocearlos, convertirlos en vectores y guardarlos en una base de datos preparada para búsquedas.”

> “Pensadlo como preparar una biblioteca: no basta con tener los libros; hay que catalogarlos para encontrarlos después.”

---

## Diapositiva 10 — Carga de datos
**Tiempo: 45 s**

> “¿Qué le damos al sistema? Principalmente, 525 artículos científicos de IDEArq, publicados entre 2000 y 2024, en español, catalán, inglés, portugués y francés.”

> “Además, añadimos dos cosas muy importantes para las preguntas espaciales: una tabla de dataciones de C14 y un GeoJSON con los yacimientos y sus coordenadas.”

> “Ese GeoJSON es clave: no es un artículo; es una capa de datos geográficos. Y eso cambia por completo el tipo de preguntas que el sistema puede responder.”

---

## Diapositiva 11 — División en chunks
**Tiempo: 40 s**

> “Los artículos no se guardan enteros. Se dividen en fragmentos pequeños, de unos 800 caracteres, con un poco de solapamiento.”

> “¿Por qué? Porque el modelo no puede leer 20 páginas en cada pregunta, y porque buscar en fragmentos pequeños es más preciso. Pero hay un equilibrio: un fragmento demasiado grande mete ruido; uno demasiado pequeño pierde contexto.”

> “El solapamiento evita que una idea que cae entre dos fragmentos se pierda.”

---

## Diapositiva 12 — Embeddings
**Tiempo: 45 s**

> “Cada fragmento se convierte en un vector: una lista de números que representa su significado. No guarda las palabras exactas; guarda una especie de posición en un mapa de significados.”

> “Así, dos textos que hablan de lo mismo quedan cerca, aunque usen palabras distintas. Eso permite buscar por significado y no solo por coincidencia literal.”

> “Hemos probado dos modelos multilingües, GTE y E5, porque el corpus está en varios idiomas. Los vectores se guardan en Weaviate, una base de datos vectorial.”

---

## Diapositiva 13 — Recuperación y generación
**Tiempo: 45 s**

> “Cuando llega una pregunta, se convierte en un vector con el mismo modelo. El sistema busca los fragmentos más parecidos y los pasa al modelo de lenguaje junto con la pregunta.”

> “El modelo no responde de memoria: responde mirando esos fragmentos. Eso es el RAG: recuperar primero, generar después.”

> “Usamos modelos pequeños y abiertos, como Phi-4-mini, Qwen3-4B y Llama-3.2-3B. No necesitamos un modelo gigante; necesitamos que use bien la evidencia.”

---

## Diapositiva 14 — Limitaciones del sistema actual
**Tiempo: 50 s**

> “Esta primera versión funcionaba, pero tenía tres problemas.”

> “Primero: a veces el dato existía en el corpus, pero no llegaba al contexto. El modelo respondía ‘no hay información suficiente’ aunque la respuesta estuviera en algún artículo.”

> “Segundo: las preguntas espaciales. Si preguntamos por un radio, una distancia o un yacimiento cercano, el modelo intenta calcularlo a mano. Y ahí inventa: fechas, distancias, coordenadas.”

> “Tercero: los PDFs pesan mucho más que el GeoJSON. Hay miles de fragmentos de artículos y solo unos miles de registros geográficos. En la búsqueda vectorial, los PDFs desplazan a los datos espaciales.”

---

## Diapositiva 15 — Nueva arquitectura: un router, dos rutas
**Tiempo: 50 s**

> “La solución no fue cambiar el modelo, sino cambiar la arquitectura.”

> “Añadimos un router determinista: un conjunto de reglas que decide qué tipo de pregunta tenemos. No es un modelo el que decide; son reglas escritas en código, reproducibles y auditables.”

> “Si la pregunta es documental, va por la ruta RAG: búsqueda vectorial, híbrida o multiquery, con grafo bibliográfico y reranking.”

> “Si la pregunta es espacial —radio, distancia, región, fecha—, va por la ruta espacial: consulta los datos geográficos directamente. El LLM no calcula; redacta.”

> “La idea es: cada tipo de pregunta tiene una herramienta adecuada.”

---

## Diapositiva 16 — Consulta: Segunda Edad del Hierro en León
**Tiempo: 50 s**

> “Probamos esta pregunta con tres configuraciones.”

> “La búsqueda vectorial fue la mejor: recuperó una lista de diez yacimientos, con Lancia, Valencia de Don Juan, Castroventosa…”

> “La búsqueda híbrida con multiquery y reranking mejoró respecto a su versión sin reranking, pero siguió por debajo del vector. Y con Llama, el reranking incluso empeoró el resultado y el modelo terminó alucinando con distancias que el contexto no permitía calcular.”

> “La lección es incómoda pero importante: añadir más componentes no garantiza mejores resultados. A veces la solución simple es la mejor.”

---

## Diapositiva 17 — Grafo bibliográfico
**Tiempo: 45 s**

> “Otra fuente de información son los metadatos de los artículos: título, autores, fecha, relaciones entre publicaciones.”

> “Los convertimos a RDF, un formato de grafo, y los consultamos con SPARQL. ¿Para qué? Para preguntas que los fragmentos de texto no resuelven bien: quién escribió un trabajo, en qué año, qué relación tiene con otro.”

> “Además, permite citar la fuente bibliográfica de forma trazable.”

---

## Diapositiva 18 — Grafo bibliográfico: visual
**Tiempo: 15 s**

> “Aquí vemos el grafo. No hace falta entender cada nodo: lo importante es que las relaciones están explícitas y se pueden consultar.”

---

## Diapositiva 19 — Ruta espacial
**Tiempo: 45 s**

> “La ruta espacial es la pieza que más cambia el sistema.”

> “Antes, el RAG sí intentaba calcular distancias, pero las estimaba el LLM. Y las estimaba mal. Además, los PDFs pesaban más que el GeoJSON, así que los datos espaciales ni siquiera llegaban al contexto.”

> “Ahora, cuando la pregunta es espacial, el sistema consulta directamente el GeoJSON: filtra por radio, distancia, región o fecha. Devuelve listas, distancias y cronologías.”

> “El LLM ya no calcula. El LLM redacta lo que ha calculado el sistema.”

---

## Diapositiva 20 — Antes y después: Q1, radio de 30 km de Jaén
**Tiempo: 45 s**

> “Un ejemplo: ‘¿Qué yacimientos hay en un radio de 30 km de Jaén?’”

> “Antes, el sistema respondía con dos yacimientos, Venta del Rapa y Marroquíes Bajos, y decía que no había información suficiente para el resto. Es decir: respondía, pero mal e incompleto.”

> “Después, la ruta espacial devuelve los diez yacimientos, con su distancia a Jaén: desde Marroquíes Bajos a 2 km hasta Cerro de los Vientos a 28,1 km.”

> “La diferencia no es cosmética: antes faltaba la mayor parte de la respuesta; ahora está completa.”

---

## Diapositiva 21 — Antes y después: Q2, radio de 20 km de Ca Na Costa
**Tiempo: 35 s**

> “Otro caso: ‘¿Qué yacimientos hay en un radio de 20 km de Ca Na Costa?’”

> “Antes decía que no había información suficiente. Después devuelve Cap de Barbaria II a 8,9 km, Sa Cala a 9,8 km y Can Sergent I a 18,9 km.”

> “Otra vez: el dato estaba en el GeoJSON; el problema era que la búsqueda vectorial no lo ponía delante del modelo.”

---

## Diapositiva 22 — Agente espacial
**Tiempo: 45 s**

> “La ruta espacial resuelve preguntas que ya están en nuestro GeoJSON. Pero hay preguntas que necesitan geometría externa: por ejemplo, cuál es la capital de provincia más cercana a un yacimiento.”

> “Para eso tenemos un agente espacial. No es un LLM que calcula: es un LLM que elige una herramienta.”

> “Descargamos una vez los datos del IGN: provincias, municipios, coordenadas. En ejecución, un programa de Python calcula con geopandas y shapely. El LLM solo elige el comando y explica el resultado.”

> “Y mostramos el comando y el JSON para que el cálculo se pueda auditar.”

---

## Diapositiva 23 — Agente: capital más cercana
**Tiempo: 30 s**

> “Ejemplo: ‘¿Cuál es la capital de provincia más cercana a Eras del Alcázar?’”

> “El programa calcula: Jaén, a 46,267 km. El LLM no ha inventado la cifra; la ha calculado Python. El LLM solo la redacta.”

> “Esto es importante: separamos cálculo y lenguaje. La cifra es verificable; la redacción puede fallar.”

---

## Diapositiva 24 — Agente: agregación
**Tiempo: 35 s**

> “Y puede hacer agregaciones: ‘¿Cuántos yacimientos únicos están a menos de 5 km de su capital de provincia más cercana?’”

> “La respuesta son 57 yacimientos. La ruta espacial normal no resuelve esto, porque necesita el vecino más cercano de cada yacimiento. El agente sí.”

> “El método es explícito: cálculo de vecino más cercano, eliminación de duplicados y filtro de distancia.”

---

## Diapositiva 25 — Conclusiones
**Tiempo: 50 s**

> “Cinco ideas para terminar.”

> “Primera: la recuperación vectorial no sirve para todo. Los PDFs pesan más que el GeoJSON; las preguntas espaciales necesitan una ruta propia.”

> “Segunda: la ruta espacial convierte preguntas espaciales en evidencia verificable. Y lo hace con reglas explícitas, no con un modelo opaco.”

> “Tercera: recuperar bien no implica responder bien. El siguiente cuello de botella es la generación: el LLM tiene que saber usar listas, distancias y cronologías.”

> “Cuarta: la ruta espacial y el agente se complementan. Uno responde con el corpus; el otro resuelve geometría ad hoc.”

> “Quinta: más componentes no significa mejores resultados. El reranking solo ayudó a variantes que partían peor; no superó a la búsqueda vectorial. Es un resultado negativo, pero útil: no complicar el sistema donde no hay ganancia.”

---

## Diapositiva 26 — Gracias
**Tiempo: 10 s**

> “Gracias por su atención. Estaré encantada de responder preguntas.”

---

# Consejos de exposición

- **No leer las diapositivas.** Usa el guion como apoyo; mira al público.
- **Una idea por diapositiva.** Si te pierdes, vuelve a: “recuperar primero, generar después”.
- **Evita GraphQL, RDF y MRR** salvo que alguien pregunte.
- **Usa analogías:** biblioteca, fichas, mapa de significados, calculadora.
- **No vendas el sistema como perfecto.** La conclusión fuerte es: “hemos mejorado la evidencia; ahora el reto es la generación”.

---

# Posibles preguntas y respuestas breves

**¿Por qué no entrenar el modelo con vuestros datos?**  
Porque cambiaría el modelo cada vez que cambia el corpus. Con RAG actualizamos los documentos, no el modelo.

**¿Por qué no usar un modelo más grande?**  
Porque el problema principal no era el tamaño, sino que el dato correcto no llegaba al contexto.

**¿La ruta espacial sustituye al RAG?**  
No. Lo complementa. El RAG sigue siendo necesario para las preguntas documentales.

**¿El agente espacial puede equivocarse?**  
El cálculo de Python es verificable; la redacción del LLM puede fallar. Por eso mostramos comando y JSON.

**¿Qué falta?**  
Mejorar la generación, la interpretación de fechas y la cobertura de preguntas complejas.
