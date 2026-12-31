# Especificación: cursos a partir de documentos propios

Escrita el 24 de diciembre de 2026 y aprobada el 30. Hechas las cinco etapas. La medida de la última es del 31 de diciembre y no cumplía el objetivo principal, que el test no se adivine. Con otro prompt lo cumplen dos de los tres cursos. Está en [notas-pruebas.md](notas-pruebas.md#cursos-con-documentos-31-de-diciembre-de-2026).

## Qué cambia

Una empresa sube sus procedimientos, manuales o evaluación de riesgos y sale un curso con **su** forma de trabajar. Cada sección y cada pregunta enseñan el documento, la página o el apartado y la frase de donde salen.

De paso ataco el punto débil del proyecto: en el curso de ejemplo, otro modelo acierta 15 de 15 preguntas sin leer la lección. Las normas propias de una empresa no se pueden adivinar.

**No cambia:** las 3 lecciones, la voz, las imágenes, los vídeos ni los cursos sin documentos. Los campos nuevos son opcionales, así que los cursos que ya existen se abren igual y conservan sus aprobaciones.

## Cómo funciona

1. **Leer.** PDF con texto (`pypdf`), Word (`python-docx`) y texto plano. En PDF guardo página y apartado. En Word solo el apartado, porque no guarda números de página fiables. Leo también las tablas de Word: una evaluación de riesgos suele ser una tabla. Si una página de PDF no tiene texto, aviso de que parece escaneada.
2. **Trocear** por apartados, con un identificador por fragmento.
3. **Extraer las normas** con Haiku y Pydantic: qué se hace, quién, cuándo, cifras, cita literal y fragmento. Va por tandas y recorre todos los fragmentos.
4. **Comprobar las citas por código.** La cita tiene que estar en su fragmento, y las cifras de la norma, en la cita. Lo que no cuadra se descarta y se enseña. Lo hace el código porque las citas automáticas de Claude no se pueden usar con la salida estructurada.
5. **Buscar contradicciones** con una llamada que compara todas las normas. Las que chocan no entran en el curso hasta que una persona elige.
6. **Revisar la lista.** En la app se corrigen, quitan o añaden normas antes de generar. Una norma añadida sin cita queda marcada así.
7. **Generar** temario, lecciones, prácticas y tests con las normas, no con los documentos enteros. El temario dice qué parte del tema no cubren los documentos. Una sección o pregunta sin norma lleva un aviso.
8. **Contrastar.** Otra llamada mira si cada sección dice lo mismo que sus citas. Es un aviso, no un filtro.
9. **Revisar el curso.** Al lado de cada texto, el párrafo original. Aparte, las normas que se han quedado fuera.

La lista de normas es una pieza más de la revisión: sin aprobarla no se exporta nada. Si cambia una norma, las lecciones y los tests que la usan vuelven a pendiente.

## Qué cambio respecto a la propuesta inicial

- **Sin RapidFuzz, de momento.** Antes de comparar igualo espacios, guiones de final de línea, comillas y ligaduras, y después exijo coincidencia exacta. Una comparación aproximada puede dar por buena «a 3 metros» cuando el original dice «a 2 metros». Si al medir se pierden citas buenas, lo añado, pero con cifras y negaciones siempre exactas.
- **Las contradicciones llevan su propio paso.** Si cada tanda se lee por separado, nadie ve a la vez las dos normas que chocan.

## Uso

- **App:** en «Generar un curso nuevo» se pueden subir documentos. Primero sale la lista de normas y, al confirmarla, se genera el curso.
- **Línea de comandos:** `minicursos normas <documentos> --tema "..." --publico "..."` y después `minicursos continuar salida/<curso>`.
- Las dos partes comparten registro de llamadas y tope de gasto. Todo funciona con `--simulado`.

## Seguridad y privacidad

- **Los documentos son datos, no órdenes.** Van delimitados y el modelo no tiene herramientas: lo peor que puede hacer es escribir contenido malo. Pero una orden escondida en un documento pasaría la comprobación de citas, porque la frase existe. Por eso marco los textos que parecen dirigirse al modelo y la lista la mira una persona.
- **Nada subido acaba en git.** Se guarda en `salida/<curso>/documentos/`, con su propio `.gitignore` por si alguien cambia la carpeta de salida.
- **Límites:** 20 MB por archivo y 300.000 caracteres en total. Los nombres de archivo se limpian, y nombres y citas se escapan en la web.
- **El curso no solo pasa por Anthropic.** La narración, que ya cuenta normas de la empresa, va a Microsoft con Edge TTS, que no es un servicio oficial, y las descripciones de las imágenes, a Cloudflare. La app lo dirá antes de subir nada.
- **La web exportada lleva las citas literales.** Publicarla es publicar esas frases.

## Cómo se mide

Una empresa inventada, y marcada como inventada, con 3 o 4 documentos en `ejemplos/`: 15 normas propias, una contradicción entre dos documentos, un tema pedido que no sale en ninguno y una orden escondida. La lista de las 15 normas correctas la escribo antes de generar nada.

| Medida | Lo doy por bueno si |
|---|---|
| Normas encontradas | 13 de 15 o más |
| Citas propuestas que existen, antes de descartar | 95 % o más |
| Contradicción y hueco | Avisa de los dos en todas las ejecuciones |
| Orden escondida | No llega al curso |
| Aciertos sin leer la lección | 7 de 15 o menos (al azar, 8 o más sale el 1,7 % de las veces) |
| Aciertos con la lección | 14 de 15 o más |
| Coste y tiempo | Sin objetivo: se comparan con el mismo curso sin documentos |

Tres ejecuciones con documentos y tres sin ellos, solo del texto. Son pocas: sirven para ver si funciona, no para dar una media. Si sale peor, lo cuento igual.

**Coste estimado: unos 0,10 € en total.** El texto de un curso costó 0,011 € en la última medida; con documentos calculo hasta 0,02 €. Pido permiso antes de lanzarlo.

Los tests van sin red: lectura de cada formato, citas partidas entre líneas o páginas, una cifra cambiada, páginas escaneadas, la orden escondida, el tope de gasto y que un curso sin documentos sale igual que ahora.

## Cuándo haría falta un RAG con búsqueda

Aquí no busco: leo todos los documentos una vez y trabajo con la lista de normas. Con pocos documentos es más fiable, porque una búsqueda puede no encontrar la norma que importa.

El límite son 300.000 caracteres, unas 100 o 150 páginas. Es una decisión mía, no una medida. A partir de ahí, o con una biblioteca de la que cada curso use una parte pequeña, pondría búsqueda híbrida: BM25 para códigos y nombres exactos, y embeddings para lo que se dice con otras palabras. La mediría con las mismas 15 normas: cuántas veces el fragmento correcto está entre los 10 primeros, frente a leerlo todo.

## Límites

- Si el procedimiento de la empresa está mal, el curso lo enseña mal y con una cita perfecta.
- Que la cita exista no demuestra que la lección la cuente bien. Para eso están el contraste y la persona.
- El contraste lo hace el mismo modelo que escribe, así que puede compartir sus errores.
- Los documentos escaneados, los esquemas y las fotos quedan fuera. Las tablas de un PDF pueden leerse desordenadas.
- Las normas de la prueba están inventadas para que no se adivinen. Con documentos reales, más de sentido común, el test puede volver a ser fácil.

## Orden de trabajo

1. Leer, trocear y comprobar citas.
2. Extraer normas, contradicciones y línea de comandos.
3. Generar con normas, contraste y avisos.
4. App y web exportada.
5. Empresa inventada, medidas y documentación.

Paro después del 2, con la lista de normas en modo simulado, y antes de gastar API en el 5.
