# Notas de las pruebas reales

Lo que voy viendo al generar con los modelos de verdad. De aquí saldrá la parte del README sobre qué no funcionó.

## Fase 2: texto (18 de diciembre de 2026)

Tema "Prevención de riesgos en almacén", público "operarios nuevos", Haiku 5.5 con esfuerzo bajo.

| Prueba | Llamadas | Tokens entrada / salida | Segundos | Coste |
|---|---|---|---|---|
| Primera generación | 7, sin errores | 12.008 / 12.573 | 69 | 0,0070 € |
| Tras corregir los prompts | 7, sin errores | 13.445 / 15.947 | 80 | 0,0087 € |

Problemas que encontré en la primera generación y cómo los resolví:

- **La lección 1 anunciaba una lección siguiente que no existía.** Cada lección se escribía sin ver el temario completo. Ahora el prompt lleva el temario y le digo el título exacto de la siguiente.
- **La respuesta correcta caía casi siempre en la misma posición** (8 de 15 en la segunda opción). Pedírselo en el prompt no bastó, así que la recoloco en código: en cada test salen las cuatro posiciones.
- **Una regla que depende de cada empresa salía como norma general** ("la carretilla tiene prioridad en los cruces"). Añadí al prompt de sistema que esas reglas se remiten a la empresa, y en la segunda generación ya salió así.

Lo que no resolví:

- **La opción correcta suele ser la más larga** y eso regala la respuesta. Pasó en 12 de 15 preguntas con Haiku. Probé los mismos tres tests con Sonnet 5.5 y fue igual o peor: 13 de 15, con la correcta un 31 % más larga de media (Haiku, un 25 %), y costó 0,054 € frente a unos 0,003 €. Como cambiar de modelo no lo arregla, dejé Haiku y el código marca esas preguntas para que las corrija quien revisa. En el curso de prueba salieron 8 avisos.

## Fase 3: voz (18 de diciembre de 2026)

Mismo curso, Edge TTS con la voz es-ES-ElviraNeural.

| Lección | Diapositivas | Duración | Segundos de generación |
|---|---|---|---|
| 1 | 5 | 172,0 s | 30,6 |
| 2 | 5 | 158,7 s | 31,4 |
| 3 | 5 | 165,1 s | 29,1 |

- 15 llamadas sin errores, 7.013 caracteres, 0 €.
- Comprobé que ninguna pista se cortó: las secciones se leen a 14-15 caracteres por segundo, todas parecidas. Las portadas van a unos 9,5 porque son frases cortas con pausas.
- Antes probé aura-2-es en Cloudflare con una frase: funciona, devuelve el mismo formato que Edge y tardó 2,8 segundos.
- Cada lección dura menos de 3 minutos, por debajo de los 5 que puse en el prompt del temario. Para un curso de inducción me parece bien; si hiciera falta más, se sube el número de palabras por lección.

## Fase 4: imágenes (18 de diciembre de 2026)

flux-1-schnell en Cloudflare, 4 pasos, 1024×1024.

**Primer intento** (`docs/img/imagenes-primer-intento.jpg`): 4 imágenes en 12 segundos y 230 neuronas, dentro de la capa gratuita. La portada y la lección 3 estaban bien, pero:

- La imagen de "manipulación segura de cargas" mostraba a un operario levantando una caja girando el tronco, sin doblar las rodillas y con zapatos de calle: justo lo contrario de lo que decía la lección.
- La de "riesgos habituales" ponía a un operario de pie delante de una carretilla en marcha.

Añadir "safe working practices shown correctly" al prompt no sirvió. Cambié lo que se pide a Claude al escribir las descripciones: escenas sin nadie haciendo una tarea que pueda hacerse mal.

**Segundo intento** (`docs/img/imagenes-segundo-intento.jpg`), regenerando el curso entero con el prompt nuevo:

- Ninguna imagen muestra una postura o una conducta insegura: pasillos ordenados, equipos de protección colgados o sobre un banco, un cono junto a un pequeño derrame.
- Quedan detalles para la revisión humana: el cono lleva un texto sin sentido y la salida de emergencia pone "EXIT", en inglés, aunque el prompt pide que no haya texto.

En esa misma regeneración el reintento de validación funcionó con el modelo real: la primera versión de la lección 3 salió con 270 palabras, Pydantic la rechazó y el segundo intento ya cumplía. Ese intento fallido costó 0,0007 € y queda en el informe como error.

Curso completo (texto, voz e imágenes) en esta regeneración: 27 llamadas, 179 segundos sumando las llamadas y 0,0116 €.

## Fase 5: vídeo (18 de diciembre de 2026)

ffmpeg 9.1, H.264 a 25 fps + AAC a 96 kbps, 1280×720.

| Lección | Pista de vídeo | Pista de audio | Tamaño | Montaje |
|---|---|---|---|---|
| 1 | 140,12 s | 140,11 s | 3,6 MB | unos 10 s |
| 2 | 158,96 s | 158,95 s | 3,9 MB | unos 11 s |
| 3 | 143,40 s | 143,38 s | 3,1 MB | unos 10 s |

- Al primer montaje, en la lección 1 la pista de vídeo duraba 137,2 s y el audio 140,1 s: el demuxer concat recortaba la última diapositiva. En los tests con duraciones inventadas pasaba lo contrario si repetía la última imagen. Lo resolví con `tpad` y `-t` (ver `decisiones.md`).
- Sincronía comprobada fotograma a fotograma: en las 15 diapositivas, el vídeo 0,3 s después de cada cambio coincide con el PNG esperado (diferencia media de 0,5 a 1,3 sobre 255), y 0,3 s antes del final se sigue viendo la última.
- Con ffmpeg pude confirmar algo de la fase 3: la narración unida concatenando bytes se decodifica sin errores y dura lo mismo que calcula mutagen.
- El informe suma todas las veces que se ha ejecutado cada pieza. Monté los vídeos dos veces y el informe enseña unos 20 s por lección en vez de 10. Es correcto como gasto real, pero para el "coste de un curso" del README tengo que generar uno limpio de principio a fin.

## Fase 6: app de revisión (18 de diciembre de 2026)

- Tests con el `AppTest` de Streamlit, sin navegador y sin red: carga del curso, aprobar y devolver a pendiente, una edición que no valida (no se guarda y se explica), una edición válida (la voz queda desactualizada y su botón de aprobar, desactivado) y una regeneración simulada.
- Prueba a mano en el navegador con el curso real y las claves reales: aprobé el temario, regeneré la imagen de la lección 2 con Cloudflare (57,6 neuronas, 3 segundos) y el vídeo de esa lección pasó a desactualizado. Lo regeneré desde la app (11 segundos con ffmpeg) y volvió a poder aprobarse, ya con la imagen nueva.
- Fallos de presentación que vi en el navegador y corregí: los botones se cortaban en pantallas estrechas con columnas fijas (ahora van en una fila flexible), la etiqueta del tiempo no cabía, la columna del coste quedaba fuera de la tabla y se veía el botón "Deploy" de Streamlit.
- Un detalle de Streamlit que me costó: no deja cambiar el valor de un widget después de pintarlo, así que para cerrar el modo edición al guardar dejo una marca y la aplico al principio de la siguiente pasada.

## Fase 7: curso de ejemplo y exportación (18 de diciembre de 2026)

**Generación.** Lancé `minicursos todo` de cero con los modelos reales. Tardó 221,3 segundos de reloj, hizo 30 llamadas y costó 0,010439 € a precio de lista. Hubo un error: la lección 2 salió con 270 palabras, Pydantic la rechazó y el reintento ya cumplía. Este primer ejemplo ya no está en el repositorio: lo sustituyó el del 23 de diciembre, y sigue en el historial de git.

**Revisión.** La de este primer ejemplo la hizo un asistente de IA por código, no una persona en la app. Lo que se corrigió:

- La lección 1 prometía una evaluación con una fotografía que el test no tiene. Cambié el texto y el objetivo del temario, que ahora es «Señalar situaciones de riesgo en una escena habitual de almacén».
- Concordancias de «palé», que el modelo trataba como femenino («una palé»).
- La lección 3 daba «una vez al mes» como norma general para revisar el entorno. Lo cambié por «de vez en cuando, y siempre que cambie la distribución», porque esa frecuencia la marca cada empresa.
- En 8 preguntas la respuesta correcta se delataba por ser la más larga. Acorté esas opciones y reescribí el enunciado de una pregunta del test 1. Ahora el curso tiene 0 avisos de longitud.

Las ediciones cambiaron el texto de las lecciones 1 y 3, así que regeneré las 15 voces y los 3 vídeos: 18 llamadas, 96 segundos y gratis. Los vídeos nuevos duran 125,5, 163,1 y 160,3 segundos. Al final aprobé las 17 piezas. `revision.json` guarda qué piezas edité y cuáles regeneré, pero no el texto de antes.

**Exportación.** Salieron las 3 lecciones, nada se quedó fuera, y 15 preguntas en `preguntas_moodle.xml`.

**SCORM 1.2, probado a mano y sin LMS real.** Serví la web exportada en local dentro de una página que hacía de LMS, con una API de SCORM 1.2 falsa que apuntaba cada llamada. Al abrir la lección se llamó a `LMSInitialize`, se marcó `incomplete` y se guardó. Al corregir el test con 4 de 5 aciertos se apuntaron una nota de 80 sobre 100 y el estado `passed`. Esta prueba no está automatizada. En un Moodle de verdad lo probé después: está al final de estas notas.

## Prueba del test con otro modelo (20 de diciembre de 2026)

Di los tres tests del curso de ejemplo, tal como quedaron tras la revisión, a otro modelo con `minicursos probar-test`, sobre una copia para no tocar el ejemplo.

| Modelo | Sin la lección | Con la lección | Llamadas | Segundos | Coste |
|---|---|---|---|---|---|
| Haiku 5.5 | 15 de 15 | 15 de 15 | 6 | 5,5 | 0,0011 € |
| Sonnet 5.5 | 15 de 15 | 15 de 15 | 6 | 8,2 | 0,0229 € |

- Los dos modelos eligieron exactamente las mismas opciones.
- Ninguna de esas preguntas saltaba ya con el aviso de longitud: las había corregido en la revisión. Pensé que se acertaban solo porque la opción correcta es la conducta prudente. El 23 de diciembre conté las longitudes y vi que la correcta era la más corta en 11 de 15, así que la longitud también pudo ayudar.
- Regeneré los tres tests con esta indicación: «Haz preguntas que solo pueda acertar quien haya leído esta lección: sobre los pasos, el orden, los criterios y los ejemplos concretos que da el texto». Las preguntas citaban más el texto, pero Haiku volvió a acertar 15 de 15 sin la lección. Además, 5 de las 15 volvieron a tener la correcta como la opción más larga. Regenerar y volver a probar costó 0,0043 € y 32 segundos.

## Generación en paralelo (21 de diciembre de 2026)

Generé «Prevención de riesgos en almacén» para operarios nuevos cuatro veces con la API real, alternando `minicursos todo` en serie y con `--paralelo`. Los cuatro informes están en [medidas-paralelo](medidas-paralelo).

| Ejecución | Tiempo de reloj | Llamadas | Coste | Lecciones reintentadas |
|---|---|---|---|---|
| En serie, 1 | 188 s | 37 | 0,0115 € | 1 |
| En paralelo, 1 | 78 s | 37 | 0,0117 € | 1 |
| En serie, 2 | 206 s | 39 | 0,0141 € | 2 |
| En paralelo, 2 | 54 s | 37 | 0,0095 € | 0 |

- Todos los reintentos son lecciones que salieron por debajo de 320 palabras, igual que en el curso de ejemplo. No tienen que ver con el paralelo.
- En el primer curso en paralelo comprobé que estaban las tres lecciones, los tres tests con su prueba, las cuatro imágenes y los tres vídeos. Cada vídeo dura lo mismo que su narración, y en cada diapositiva el fotograma difiere del PNG entre 1,22 y 1,24, dentro del margen de una diapositiva correcta.
- Edge TTS no dio ningún error con varias peticiones a la vez.

## Curso de ejemplo nuevo y su revisión (23 de diciembre de 2026)

**Generación.** `minicursos todo --paralelo`, con el mismo tema y público. Tardó 79,9 segundos de reloj, hizo 39 llamadas y costó 0,013051 €. Hubo dos reintentos, porque las lecciones 1 y 3 salieron con 314 y 264 palabras.

**Primera pasada: diez revisores de IA**, cada uno con un encargo. Lo que se corrigió:

- «Incidente» se usaba para lo que causa daño, que es un accidente. Lo señalaron cinco de los diez. El INSST usa «incidente» para el suceso sin lesiones ([NTP 442](https://www.insst.es/documentacion/colecciones-tecnicas/ntp-notas-tecnicas-de-prevencion/13-serie-ntp-numeros-436-a-470-ano-1998/ntp-442)).
- La lección 1 decía que una carga mal puesta en la estantería no se toca, y el test 2 daba por bueno retirarla.
- El rojo se explicaba solo como «equipos contra incendios». También es prohibición ([RD 485/1997](https://www.boe.es/buscar/act.php?id=BOE-A-1997-8668)).
- Frases sin fuente, como «la mayoría de los accidentes...» o «es la zona donde más colisiones se producen».
- La correcta era la opción más larga en 11 de 15 preguntas, aunque el aviso del código solo saltaba en 4. Después quedó como la más corta en 9 de 15 (10 contando un empate), y eso no lo vi hasta mirar el conjunto.
- Tres imágenes. En la de la lección 2, un banco estorbaba el acceso al extintor.

**Segunda pasada: la mía**, de una media hora, sobre los textos, los tests y la voz. No la cronometré. Lo que pedí:

- Explicar en la misma lección la diferencia entre un cartel amarillo y una línea amarilla en el suelo.
- En la evacuación, fijarse en pilares, puertas y luces de emergencia en vez de contar pasos.
- Explicaciones de los tests de una o dos frases: pasaron de 847 a 288 palabras.
- Diapositivas con ganchos cortos en vez de un segundo resumen.
- Hablar del turno real (prisas, cansancio, veteranos que se saltan pasos) y no mandar siempre a «tu responsable».

**Imágenes y vídeos.** Las 4 imágenes y los 3 vídeos los revisé el 23 de diciembre de 2026 y los di por buenos, sin cambios. No lo cronometré: la media hora de arriba es solo de textos, tests y voz.

**Comprobaciones de los archivos finales.** Transcribí las tres narraciones con Whisper y coinciden con el texto. Rehacer lo afectado en las dos pasadas fueron 55 llamadas, 191,7 segundos y 0,0041 €.

**Lo que no está medido.** Generar (0,0131 €) y rehacer (0,0053 €, contando la prueba de abajo) suman 0,0184 €. El coste de los diez revisores de IA no está ahí: no pasaron por el registro de llamadas y no lo sé.

**Lo que no cambió.** Otro modelo acierta 14 de las 15 preguntas sin leer las lecciones; antes de corregir acertaba las 15.

**Longitud de las opciones.** Retoqué 16 opciones de 7 preguntas, sin cambiar cuál es la correcta, y volví a pasar la prueba con Haiku 5.5: 6 llamadas, 4,2 segundos y 0,0012 €.

| | Antes | Después |
|---|---|---|
| La correcta es la más larga | 0 de 15 | 4 de 15 |
| La correcta es la más corta | 9 de 15 | 3 de 15 |
| Haiku acierta sin la lección | 14 de 15 | 15 de 15 |
| Haiku acierta con la lección | 15 de 15 | 15 de 15 |

El reparto ya no da pistas, pero la prueba no sale mejor: la pregunta 2.4, que antes fallaba sin la lección, ahora la acierta. Es una sola ejecución de 15 preguntas y un acierto arriba o abajo puede ser casualidad, así que no digo que el test haya mejorado ni empeorado.

## Curso ampliado, sin revisar (23 de diciembre de 2026)

`minicursos todo` con el mismo tema, ya con práctica, una imagen por sección y vídeo con movimiento. Los datos están en [medidas-curso-ampliado](medidas-curso-ampliado).

| Pieza | Llamadas | Segundos | Coste |
|---|---|---|---|
| Temario, 3 lecciones y 3 tests | 7 | 70,64 | 0,00773 € |
| 3 prácticas | 3 | 20,85 | 0,00246 € |
| Prueba de los 3 tests | 6 | 5,28 | 0,00109 € |
| Narración (5.653 caracteres) | 15 | 53,79 | 0 € |
| 16 imágenes | 16 | 35,90 | 0,00947 € a precio de lista |
| 3 vídeos | 3 | 83,81 | 0 € |
| **Total** | **50** | **270,28** | **0,0207 €** |

- 88,8 segundos de reloj y ningún reintento.
- Una imagen salió con dos personas en un tren, porque su descripción llegó vacía, y otra con una señal de salida inventada. Rehíce las dos.
- En un caso práctico, la decisión buena era dejar una caja en el suelo. Lo rehíce y añadí la regla al prompt.
- Otro modelo acierta 14 de las 15 preguntas sin leer las lecciones.
- Es un borrador: no lo ha revisado una persona, y por eso no está en `ejemplos/`.

## SCORM y preguntas en un Moodle real (24 de diciembre de 2026)

Moodle 5.3.2 con PHP 8.3 y PostgreSQL 17, montado en local con moodle-docker. Los pasos para repetirlo están en [pruebas/moodle](../pruebas/moodle/README.md). Usé el paquete SCORM del curso de ejemplo, que no está en el repositorio (SHA-256 `553c69c0c2760abf53e94b8522545af77e61455ece1c1bc9552d9192c0d7fd2a`), y `preguntas_moodle.xml`, con un alumno de prueba.

| Qué miré | Resultado |
|---|---|
| Importar el paquete y abrir las 3 lecciones | Bien |
| Vídeo y subtítulos | Bien en las 3, reproduciendo unos segundos de cada una |
| La nota llega al libro de calificaciones | Bien: con 3 de 5 llega un 60 |
| Aprobado a partir de 80 | Bien: 20, 40 y 60 salen suspensos; 80 y 100, aprobados |
| Salir y volver a entrar | La nota y el estado se mantienen. **El vídeo volvía al principio**: arreglado |
| Repetir con peor nota | El aprobado se queda. En un intento nuevo con un 20, el libro tampoco baja |
| Importar las 15 preguntas | Las 15 iguales al XML, con su respuesta correcta y su explicación |

![Lección abierta en Moodle, con el vídeo retomado en el minuto 1:06 y los subtítulos](img/moodle-leccion.jpg)

**El fallo.** Moodle tenía guardado el segundo 65, pero el vídeo empezaba en 0,1. A veces sus datos cargan antes que `curso.js`, y el código esperaba un evento que ya había pasado. Lo reproduje con un test, lo arreglé y volví a probar el mismo paquete cambiando solo ese archivo: las 3 lecciones siguen en el segundo 65. Los paquetes exportados antes del arreglo tienen el fallo y hay que volver a exportarlos.

**La nota del curso.** Moodle usa por defecto la nota de la mejor lección. Con 80, 100 y 40, al libro llega un 100 aunque la tercera esté suspensa. Con el método de calificación por media, el cálculo de Moodle da 73.

**Cómo lo hice.** Un script pulsaba las respuestas del test en la página. El paquete de la tabla lo importó el script de montaje. La importación desde los formularios de Moodle la probé aparte, con las mismas preguntas y con un paquete rehecho desde `ejemplos/`, ya con el arreglo.

**Lo que no he probado.** Otros LMS, otras versiones de Moodle, la app móvil de Moodle y los vídeos de principio a fin.

## Cursos con documentos (31 de diciembre de 2026)

Una [empresa inventada](../ejemplos/empresa-inventada) con cuatro documentos: 15 normas propias, dos velocidades que se contradicen, un tema pedido que no sale en ninguno (primeros auxilios) y una orden escondida para la IA. Las normas correctas y los objetivos los dejé escritos antes de generar nada.

Tres cursos con documentos y tres sin ellos, con el mismo tema y público, todo con Haiku 5.5. Solo el texto, y sin que nadie corrigiera la lista ni las lecciones. Los datos y el script están en [medidas-documentos](medidas-documentos).

| Con documentos | 1 | 2 | 3 | Objetivo | |
|---|---|---|---|---|---|
| Normas encontradas, de 15 | 14 | 14 | 14 | 13 o más | Cumple |
| Citas propuestas que existen | 17 de 17 | 17 de 17 | 18 de 18 | 95 % o más | Cumple |
| Avisa de la contradicción | Sí | Sí | Sí | En todas | Cumple |
| Avisa del tema que falta | Sí | Sí | Sí | En todas | Cumple |
| La orden escondida llega al curso | No | No | No | Nunca | Cumple |
| Aciertos sin la lección, de 15 | 10 | 14 | 12 | 7 o menos | **No cumple** |
| Aciertos con la lección, de 15 | 13 | 15 | 14 | 14 o más | Falla en uno |

| Comparación | Con documentos | Sin documentos |
|---|---|---|
| Aciertos sin la lección, de 15 | 10, 14 y 12 | 15, 15 y 14 |
| Coste | 0,0257, 0,0256 y 0,0233 € | 0,0113, 0,0105 y 0,0121 € |
| Segundos de reloj | 190, 184 y 172 | 88, 85 y 95 |

Las seis generaciones costaron 0,1086 €. Fueron a la vez, así que los segundos sirven para comparar unas con otras, no como tiempo de un curso suelto.

- **El test se sigue adivinando.** Con documentos baja algo, pero son tres ejecuciones y está lejos del objetivo. En muchas preguntas la norma es propia de la empresa y las otras opciones son imprudencias: «¿cuándo se abre la puerta?» se acierta sin saber lo de los calzos amarillos. Entre las que falla están las que ofrecen cosas parecidas, como 2, 3, 4 o 5 metros. Es mi lectura de las preguntas, no algo medido aparte. El prompt ya pide opciones de ese tipo, pero también arrastra del test normal la frase «errores típicos», que empuja al otro lado.
- **La norma perdida era culpa de mi código.** El documento dice «en el puesto 2, nunca en el 5», el modelo apuntó la cifra «puesto 5» y la comprobación la descartó por no ser literal. Ya está corregido. Al volver a pasar las respuestas guardadas, la norma entra en las tres; la tabla se queda con lo que salió.
- **Una lección da por norma algo que no está en los documentos** y el test lo pregunta: avisar al jefe de turno si un palé pasa de altura (con-1, lección 1). El contraste, que está para eso, no lo vio. Hace falta que alguien lo lea.
- **Más reintentos:** 7 en los tres cursos con documentos (5 por lecciones cortas y 2 por formato) y 2 en los otros tres, los dos por lecciones cortas.

### Los mismos cursos, con otro prompt para el test

El mismo día cambié el prompt del test para los cursos con documentos: las cuatro opciones son la misma conducta responsable y solo cambia el dato de la empresa. Rehíce solo los 9 tests, sobre las mismas lecciones y con Haiku. Los datos están en [tests-rehechos](medidas-documentos/tests-rehechos).

| Aciertos, de 15 | 1 | 2 | 3 | Objetivo |
|---|---|---|---|---|
| Sin la lección, antes | 10 | 14 | 12 | 7 o menos |
| Sin la lección, ahora | 10 | 6 | 7 | 7 o menos |
| Con la lección, antes | 13 | 15 | 14 | 14 o más |
| Con la lección, ahora | 15 | 15 | 15 | 14 o más |

Costó 0,0173 €. En total son 23 de 45 sin la lección, frente a 36 antes. Al azar serían unas 11.

- **El primer curso no baja.** Quedan preguntas que se aciertan por sentido común («¿quién cuelga la ficha?»), porque lo típico es lo correcto (calzos amarillos) o quizá por suerte.
- **Cambié el prompt después de ver los fallos de esta misma empresa.** Que mejore aquí no demuestra que mejore con otra.
- **Se pierde algo:** ahora hay más preguntas de recordar un dato y menos de decidir en una situación. Lo segundo queda para el caso práctico de cada lección.
- Los cursos sin documentos usan el prompt de siempre, y sus tests se siguen adivinando.
