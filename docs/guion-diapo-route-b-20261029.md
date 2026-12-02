# Guion de diapositiva — Route B / capa GIS

## Título

**Cuando la respuesta es un mapa, no un párrafo**

Subtítulo:

**Route B: la capa GIS que convierte preguntas espaciales en evidencia**

---

## Texto de la diapositiva

### El problema

Un RAG normal busca **textos parecidos**.
No calcula radios, distancias ni listas de yacimientos.

### Lo que cambia con Route B

- Entiende cuándo la pregunta pide un radio, una distancia, una región o una fecha.
- Consulta los **datos geográficos** del yacimiento, no solo los párrafos.
- Devuelve yacimientos, distancias y cronologías.
- Si la pregunta no es geográfica, sigue usando el RAG normal.

### El resultado

En las **10 preguntas** donde se activó:

- Encuentra el dato correcto en el top-10: **20% → 100%**
- Encuentra el dato correcto en el top-5: **10% → 100%**
- Mejora la posición del dato correcto: **0,117 → 0,825**

### Ejemplo principal: Jaén

**Antes:**

> “Los yacimientos dentro de un radio de 30 km de Jaén son Venta del Rapa y Marroquíes Bajos... no hay información suficiente para identificar otros.”

**Después:**

> “Los yacimientos dentro de un radio de 30 km de Jaén son 10: Marroquíes Bajos a 2,0 km, Cerro de la Horca a 5,7 km, ... Cerro de los Vientos a 28,1 km.”

**La diferencia:** antes respondía, pero mal e incompleto. Ahora responde con la lista completa y con distancias.

### Cierre

> **Route B no sustituye al LLM: le da ojos espaciales.**

---

## Guion hablado

### 1. Gancho

“Si pregunto cuántos yacimientos hay en un radio de 30 km de Jaén, un RAG normal me devuelve párrafos que hablan de Jaén. No calcula un radio. No ordena por distancia. No me da una lista.”

### 2. El antes, bien contado

“Sin Route B, el sistema no se quedaba callado: respondía. Pero respondía mal. Decía que los yacimientos eran Venta del Rapa y Marroquíes Bajos, y que no había información suficiente para identificar más. Es decir: daba dos de diez y presentaba la respuesta como si estuviera incompleta.”

### 3. El cambio

“Route B detecta que la pregunta es espacial. Entiende que hay un radio, un punto de referencia y una lista que construir. Consulta los datos geográficos de los yacimientos, calcula distancias y devuelve la lista completa.”

### 4. El resultado que se ve

“En las diez preguntas donde se activó, la evidencia correcta pasó de aparecer en el 20% de los casos a aparecer en el 100%. Y en el top-5, del 10% al 100%. La diferencia no es cosmética: antes el dato correcto muchas veces ni estaba; ahora está y está bien posicionado.”

### 5. Segundo ejemplo

“Con Ca Na Costa, antes decía que no había información suficiente. Con Route B responde: Cap de Barbaria II a 8,9 km, Sa Cala a 9,8 km y Can Sergent I a 18,9 km.”

### 6. Tercer ejemplo

“En el Sureste, antes no encontraba las dataciones del megalitismo. Con Route B recupera el Grupo Puchena y da el rango 3845–3550 cal BC al 95%.”

### 7. Honestidad

“Pero no vendo humo: de esas diez preguntas, tres quedan claramente bien, una parcial y seis siguen fallando en la respuesta final. Route B resuelve la evidencia; el siguiente cuello de botella es que el LLM sepa usar esa evidencia.”

### 8. Cierre

“Por eso no hablo de un chatbot GIS, sino de una capa GIS determinista: Route B convierte preguntas espaciales en evidencia verificable. Eso es lo que justifica crearlo.”

---

## Preguntas que justifican su creación

| Pregunta | Antes, sin Route B | Después, con Route B |
|---|---|---|
| **Q33** — radio 30 km Jaén | Daba 2 yacimientos y decía que no había más | Lista completa de 10, con distancias |
| **Q34** — radio 20 km Ca Na Costa | “No hay información suficiente” | Cap de Barbaria II, Sa Cala y Can Sergent I, con distancias |
| **Q8** — megalitismo Sureste | “No hay información suficiente” | Grupo Puchena: 3845–3550 cal BC (95%) |
| **Q7** — Baleares | Son Matge, yacimiento incorrecto | Acierta Cova de Moleta, pero falla la fecha |

## Nota para el presentador

No decir “el agente GIS lo resuelve todo”. Decir:

- “Route B resuelve la parte espacial.”
- “El LLM sigue siendo necesario para redactar y razonar.”
- “La mejora está en la evidencia; el siguiente reto está en la generación.”
