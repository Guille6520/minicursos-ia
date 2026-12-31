# Minicursos con IA y revisión humana

Un minicurso de tres lecciones con texto, test, imágenes, voz y vídeo, generado en **menos de minuto y medio** por **0,01 €**: es el curso de ejemplo. Después lo repasaron diez revisores de IA y, al final, lo revisé yo: textos, tests y voz en **una media hora**, calculada a ojo, y las imágenes y los vídeos aparte, sin cronometrar. Con la versión actual, que añade una práctica por lección y una imagen por sección, generarlo cuesta unos **0,02 €**. Lo hice pensando en equipos de formación que hoy tardan más de un mes en sacar un curso.

Le doy un tema y un público, por ejemplo «Prevención de riesgos en almacén» para operarios nuevos, y me devuelve el temario, el texto de cada lección, un test con explicaciones, imágenes, narración y un vídeo por lección. Cada llamada a un modelo queda medida en tokens, segundos y euros.

![Reviso una pieza en la app, la apruebo y abro la lección en la web](docs/img/recorrido.gif)

## Qué problema resuelve

Producir un curso de formación lleva más de un mes en muchas empresas: guion, revisión, locución, vídeo y montaje en la plataforma. Quería comprobar si se puede bajar a 24 horas sin perder el control de lo que se publica, y con el coste medido en lugar de estimado.

El curso de ejemplo de este repositorio se generó entero en **80 segundos** y costó **0,0131 €** a precio de lista, en una sola ejecución. Revisar los textos, los tests y la voz me llevó **una media hora**, después de una primera pasada con revisores de IA que no está medida. Las imágenes y los vídeos los revisé aparte, sin cronometrar.

**Conclusión:** generar el curso ya no es el cuello de botella, y eso está medido. Lo que decide si se llega a 24 horas es la revisión humana. La mía fue de una media hora para textos, tests y voz, calculada a ojo y conociendo el proyecto, más las imágenes y los vídeos, que no cronometré. Falta medirla entera con una persona de formación.

- **Curso de ejemplo:** [ejemplos/prevencion-riesgos-almacen](ejemplos/prevencion-riesgos-almacen). Incluye la web exportada, las preguntas para Moodle, el informe de coste y el registro de cada llamada.
- **Verlo en el navegador:** https://guille6520.github.io/minicursos-ia/ejemplos/prevencion-riesgos-almacen/web/
- **Un trozo de la lección 2, con su narración:** [docs/video/leccion-2-recorte.mp4](docs/video/leccion-2-recorte.mp4)

## Cómo funciona

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/flujo-oscuro.png">
  <img alt="Flujo: tema, texto con Claude, voz e imágenes, vídeo con ffmpeg, revisión humana y exportación" src="docs/img/flujo.png">
</picture>

- **Texto.** Claude genera el temario, las lecciones y los tests como JSON con salida estructurada. Pydantic comprueba las reglas del curso: 3 lecciones, de 320 a 520 palabras cada una, 5 preguntas con 4 opciones y puntos clave cortos. Si la respuesta no cumple, se reintenta una vez enseñándole al modelo el error.
- **Práctica.** Cada lección trae un caso en el que hay que decidir con prisa, una lista para el puesto, lo que se hace y lo que no, y las preguntas que el alumno debe hacer en su centro.
- **Prueba del test.** Otro modelo responde cada test dos veces sin ver la solución: sin la lección y con ella. Si acierta sin leerla, la pregunta mide sentido común; si falla con la lección delante, la pregunta es ambigua o la clave está mal. Son avisos para quien revisa, no un filtro.
- **Diapositivas.** Cada sección de una lección es una diapositiva. Su texto es lo que se narra y sus puntos clave lo que se ve, así que voz y vídeo salen del mismo dato. Cada una lleva su propia imagen.
- **Voz.** Se genera un MP3 por diapositiva. Así sé exactamente cuánto dura cada una, y el vídeo cambia de diapositiva en el momento justo.
- **Vídeo.** Pillow dibuja las capas y ffmpeg las monta con la narración: la imagen se mueve despacio y los puntos van entrando. No uso modelos de vídeo. Los tests comprueban con fotogramas que cada cosa aparece cuando toca.
- **Revisión.** La app enseña una pieza cada vez, y se aprueba, se edita o se regenera con indicaciones. La aprobación vale para ese contenido exacto: si algo cambia después, vuelve a pendiente. Si cambia el texto de una lección, su voz y su vídeo quedan desactualizados y no se pueden aprobar hasta regenerarlos.
- **Exportación.** Solo sale lo aprobado: una web con subtítulos, avance guardado y guía para imprimir, las preguntas en XML de Moodle y un paquete SCORM 1.2 que comunica la nota del test al LMS.

Cada proveedor está detrás de una interfaz pequeña (`generar_texto`, `generar_imagen`, `generar_voz`). Para cambiar de modelo basta con tocar el `.env`.

![App de revisión](docs/img/app-revision.jpg)

## Coste y tiempo de un curso real

Generé el curso de ejemplo de principio a fin con `minicursos todo` el 23 de diciembre de 2026. Las cifras de la tabla salen de [informe_generacion.json](ejemplos/prevencion-riesgos-almacen/informe_generacion.json); cada llamada, una por línea, está en [llamadas.jsonl](ejemplos/prevencion-riesgos-almacen/llamadas.jsonl).

| Pieza | Modelo | Llamadas | Segundos | Coste |
|---|---|---|---|---|
| Temario, 3 lecciones y 3 tests | Claude Haiku 5.5 | 9 (dos repetidas) | 79,73 | 0,00946 € |
| Prueba de los 3 tests | Claude Haiku 5.5 | 6 | 5,43 | 0,00123 € |
| Narración (17 diapositivas, 7.061 caracteres) | Edge TTS | 17 | 56,66 | 0 € |
| Portada y 3 imágenes | flux-1-schnell | 4 | 15,17 | 0,00237 € a precio de lista |
| 3 vídeos | ffmpeg, en local | 3 | 68,07 | 0 € |
| **Total** | | **39** | **225,05** | **0,01305 €** |

- **Tiempo de reloj** de principio a fin: **80 segundos**. Es mucho menos que la suma de las llamadas porque se hacen varias a la vez.
- **Las llamadas repetidas:** las lecciones 1 y 3 salieron con 314 y 264 palabras, por debajo del mínimo de 320. Pydantic las rechazó y el reintento ya cumplía. Los dos intentos fallidos costaron 0,0015 € y están en el informe.
- **Las imágenes:** gastaron 230 neuronas. Las primeras 10.000 de cada día son gratis en Cloudflare, así que en la práctica generar el curso costó **0,0107 €**.

**El curso de ejemplo es anterior a la práctica y a las imágenes por sección.** Con ellas, el mismo tema hace 50 llamadas, tarda **89 segundos** y cuesta **0,0207 €** a precio de lista ([informe](docs/medidas-curso-ampliado/informe.json)). Es una sola ejecución, así que sirve de orientación y no de media. Ese curso no está en el repositorio porque todavía no lo ha revisado nadie.

### La revisión

- **Primero, diez revisores de IA.** Cada uno miró una cosa: ortografía, prevención de riesgos, afirmaciones sin fuente, tests, imágenes, vídeos... Encontraron, por ejemplo, que el curso llamaba «incidente» a lo que es un accidente, y que un test daba por bueno retirar una carga a punto de caer cuando la lección dice que no se toca.
- **Después, yo.** Revisé los textos, los tests y la voz en una media hora. Pedí explicaciones más cortas en los tests, diapositivas con menos texto y un tono más cercano a un turno real: las prisas, el apuro de parar, la maña del veterano. Eso me lo dan los años de jefe de almacén; a la IA se le había pasado.
- **Las imágenes y los vídeos** los revisé el 23 de diciembre: las 4 imágenes y los 3 vídeos, y los di por buenos. No lo cronometré, así que no entra en la media hora.
- **Rehacer lo afectado** fueron 61 llamadas más, 196 segundos y 0,0053 €: tres imágenes, la voz y los vídeos dos veces, y la prueba de los tests tres veces. Generar y rehacer suman 0,0184 €.
- **Lo que no está medido:** el coste de los diez revisores de IA. No pasaron por el registro del proyecto, así que no entran en esos 0,0184 € ni tengo una cifra que dar.
- **La voz final** la comprobé también transcribiéndola: dice lo mismo que el texto en las tres lecciones.

Qué piezas se editaron y cuáles se regeneraron está en [revision.json](ejemplos/prevencion-riesgos-almacen/revision.json), y el detalle, en [docs/notas-pruebas.md](docs/notas-pruebas.md).

### En paralelo

Con `minicursos todo`, las lecciones se siguen escribiendo una detrás de otra, porque cada una lee las anteriores para no repetirse. Lo demás arranca en cuanto tiene lo que necesita: el test, la voz y la imagen de una lección en cuanto existe su texto, y el vídeo en cuanto tiene voz e imagen. Las diapositivas de cada narración se piden a la vez.

Con `--en-serie` se hace todo de una en una. El 21 de diciembre de 2026 generé el mismo tema dos veces de cada forma, antes de ampliar los cursos. Los informes están en [docs/medidas-paralelo](docs/medidas-paralelo).

| Ejecución | Tiempo de reloj | Llamadas | Coste | Lecciones reintentadas |
|---|---|---|---|---|
| En serie, 1 | 188 s | 37 | 0,0115 € | 1 |
| En paralelo, 1 | 78 s | 37 | 0,0117 € | 1 |
| En serie, 2 | 206 s | 39 | 0,0141 € | 2 |
| En paralelo, 2 | 54 s | 37 | 0,0095 € | 0 |

- La comparación justa es la primera pareja, con el mismo reintento: unas 2,4 veces más rápido. En la segunda la diferencia se exagera, porque la ejecución en serie tuvo dos reintentos y la paralela ninguno.
- El coste no cambia: son las mismas llamadas. Lo que varía entre ejecuciones son los reintentos.
- Son dos ejecuciones de cada, así que tomo la cifra como orientativa. El curso de ejemplo, generado después en paralelo y con dos reintentos, tardó 80 segundos.

### Observabilidad

![Cascada de llamadas de un curso](docs/img/observabilidad.jpg)

- **En la app y con `minicursos observar`:** una cascada con cada llamada, el p50 y el p95 de cada modelo, los fallos, los reintentos y lo que hizo esperar a todo lo demás. En esa ejecución fueron el texto de la lección 1 (14 segundos), el vídeo de la 3 y el temario.
- **Tope de gasto por curso** (`TOPE_GASTO_EUR`, 0,25 € si no se cambia): suma todo lo gastado en el curso, también al regenerar una pieza o al continuar tras un fallo. Al llegar, se para antes de la siguiente llamada. En paralelo se puede pasar un poco, por las llamadas que ya estaban en marcha.
- **Trazas con OpenTelemetry**, opcionales, para verlo en el panel que ya use la empresa. Llevan el modelo, los tokens y el coste, nunca el contenido. Las he comprobado con tests, no contra un colector real.

### De dónde salen los precios

No he inventado ninguno. Todos están en [config/precios.toml](config/precios.toml), con su fuente y la fecha en que los consulté (18 de diciembre de 2026):

| Servicio | Precio | Fuente |
|---|---|---|
| Claude Haiku 5.5 | 0,10 $ entrada y 0,50 $ salida por millón de tokens | https://platform.claude.com/docs/en/about-claude/pricing |
| Claude Sonnet 5.5 | 2 $ y 10 $ por millón de tokens | ídem |
| Claude Opus 5.5 | 4 $ y 20 $ por millón de tokens | ídem |
| Cloudflare Workers AI | 0,011 $ por 1.000 neuronas, 10.000 neuronas gratis al día | https://developers.cloudflare.com/workers-ai/platform/pricing/ |
| flux-1-schnell | 4,80 neuronas por bloque de 512×512 y 9,60 por paso | ídem |
| Deepgram aura-2-es | 0,030 $ por 1.000 caracteres | ídem |
| Edge TTS | Gratis, cliente no oficial | https://github.com/rany2/edge-tts |
| Cambio dólar/euro | 1 € = 1,0704 $ | Referencia del BCE: https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml |

Si un modelo no tiene precio en ese archivo, la llamada falla antes de hacerse, en vez de apuntar un coste inventado.

## Por qué elegí cada modelo

El razonamiento completo, con cifras, está en [docs/decisiones.md](docs/decisiones.md). Resumido:

- **Claude Haiku 5.5 para el texto.** El texto de un curso cuesta menos de un céntimo y la calidad basta para un borrador que luego revisa una persona.
  - El esfuerzo va en `low`, porque el razonamiento interno del modelo se cobra como salida.
  - Si un modelo mejor mereciera la pena en algún sitio, sería en el test (`CLAUDE_MODELO_TEST`), porque es donde un error se nota más.
  - Lo probé con Sonnet 5.5: los tres tests costaron 0,054 € en vez de unos 0,003 €, y no resolvió el problema que tenía. Por eso sigo con Haiku.
- **flux-1-schnell en Cloudflare para las imágenes.** Una imagen gasta unas 58 neuronas, así que un curso entero entra en la capa gratuita diaria. Los modelos de Leonardo del mismo catálogo dan más calidad, pero gastan unas 40 veces más.
- **Edge TTS para la voz.**
  - A favor: es gratis y suena natural en castellano (voz es-ES-ElviraNeural).
  - En contra: no es oficial, así que dejé **Deepgram aura-2-es** detrás de la misma interfaz (`PROVEEDOR_VOZ=cloudflare`). Con aura-2-es la narración de este curso habría costado unos 0,21 $.
- **Sin modelo de vídeo.** Para un curso interesa que el texto clave se lea bien y cambie justo cuando lo dice la voz. Un montaje con ffmpeg lo consigue gratis y siempre igual; un modelo de vídeo sería caro, lento y dibujaría las mismas posturas incorrectas que el de imagen.

## ¿Y un curso de varias horas?

Hoy el curso tiene siempre 3 lecciones, y no he generado ninguno más largo.

**Lo medido**, con el curso de ejemplo y en una ejecución: 8,8 minutos de vídeo, 0,0131 € y 80 segundos de generación. Revisar los textos, los tests y la voz, una media hora a ojo. Las imágenes y los vídeos no los cronometré, así que no están en la tabla.

**Lo extrapolado**, suponiendo que todo crece igual que el vídeo. Un curso de 2 horas serían unas 14 veces el de ejemplo:

| | 8,8 minutos (medido) | 2 horas (extrapolado) |
|---|---|---|
| Generar, coste | 0,0131 € | unos 0,18 € |
| Generar, tiempo | 80 s | unos 18 minutos |
| Revisar textos, tests y voz, una persona | media hora, a ojo | unas 7 horas |

- **El coste de generar no es el problema.** Con práctica e imagen por sección sube algo más, y cada lección lee las anteriores, así que el texto crecería un poco más deprisa que en la tabla. Aun así hablamos de céntimos.
- **El tiempo de revisión sí.** Siete horas, sin contar imágenes ni vídeos, caben en las 24, pero son un día entero de una persona que sepa del tema, y nadie revisa igual de bien la séptima hora que la primera.
- **Lo que no sé** es si la calidad aguanta: con más lecciones hay más riesgo de repetirse o contradecirse. Eso habría que probarlo antes de prometer nada.

## Qué no funcionó

Los detalles y las cifras están en [docs/notas-pruebas.md](docs/notas-pruebas.md).

- **Las imágenes enseñaban a hacerlo mal.**
  - Lo que pasó: en la primera prueba, la imagen de «manipulación segura de cargas» mostraba a alguien levantando una caja girando la espalda y con zapatos de calle. Otra ponía a un operario delante de una carretilla en marcha.
  - Lo que no sirvió: pedir «prácticas seguras» en el prompt.
  - Lo que sí: pedir escenas en las que nadie haga una tarea que se pueda hacer mal (el entorno ordenado, el equipo de protección, el material).
  - El antes y el después están en [docs/img](docs/img).
- **La respuesta correcta se delata por su longitud.**
  - Salía la más larga en 12 de 15 preguntas con Haiku y en 13 de 15 con Sonnet, aunque el prompt lo prohíbe.
  - No lo he resuelto con el modelo: el código marca las más claras y quien revisa las corrige. En el curso de ejemplo la correcta era la más larga en 11 de 15.
  - Al corregirlo me pasé al otro lado: quedó como la más corta en 9 de 15, y eso también se adivina. Ya está repartido: la más larga en 4 y la más corta en 3. Ninguna pregunta suelta llamaba la atención, así que ahora hay además un aviso para el conjunto. Salta con 8 de 15, que por azar pasaría como mucho un 3,5 % de las veces.
- **Los tests se aciertan sin leer la lección.**
  - Di los tres tests del primer curso de ejemplo, ya corregidos, a otro modelo sin la lección: Haiku acertó las 15 preguntas, y Sonnet también. En el curso de ejemplo actual, Haiku acertó 14 tras la revisión y las 15 después de equilibrar las longitudes. Al azar, acertar las 5 de un test pasa una vez de cada mil.
  - Creo que el problema es de fondo: en prevención de riesgos, la opción correcta casi siempre es la conducta prudente, y eso se adivina. No lo tengo separado del todo, porque en esos tests corregidos la correcta era la más corta en 11 de 15 y pudo ayudar. En el ejemplo actual está repartida (la más larga en 4, la más corta en 3) y Haiku las acierta igual. Son 15 preguntas y una ejecución de cada: ni demuestra que el cambio mejore el test ni que lo empeore.
  - Regenerar los tests pidiendo preguntas que exijan haber leído la lección tampoco sirvió: otra vez 15 de 15.
  - Lo que sí hace la prueba es decírselo a quien revisa, con una cifra en vez de una impresión.
- **Los documentos de la empresa no bastaban: había que cambiar también las preguntas.**
  - Creía que un test sobre normas propias no se podría adivinar. Lo medí con una empresa inventada: tres cursos con sus documentos y tres sin ellos, solo el texto y sin que nadie corrigiera nada.
  - Sin leer la lección, Haiku acierta 10, 14 y 12 de 15 con documentos, y 15, 15 y 14 sin ellos. Mi objetivo era 7 o menos.
  - Leyendo las preguntas, creo que el motivo son las opciones malas: muchas son imprudencias evidentes, así que gana la prudente aunque no se sepa la norma. El prompt pedía lo contrario, pero arrastraba del test normal la frase «errores típicos».
  - Cambié el prompt para que las cuatro opciones sean la misma conducta y solo cambie el dato de la empresa (otro canal, otra distancia, otro sitio). Con las mismas lecciones bajó a 10, 6 y 7 de 15, y leyendo la lección acierta las 15 en los tres. Dos de tres cumplen. Es la misma empresa con la que encontré el problema, así que falta probarlo con otra.
  - Lo que sí funciona: encontró 14 de las 15 normas en las tres ejecuciones, avisó de la contradicción y del tema que faltaba, y no hizo caso a una orden escondida en un documento. La norma perdida era un fallo de mi comprobación, ya corregido.
  - Todo está en [docs/notas-pruebas.md](docs/notas-pruebas.md) y [docs/medidas-documentos](docs/medidas-documentos).
- **Lo aprobado podía dejar de ser lo que aprobé.** Regenerar una pieza por la línea de órdenes no le quitaba el visto bueno, y se podía exportar algo que nadie había mirado. Lo encontré en una auditoría del proyecto; ahora la aprobación guarda una huella del contenido. El resto de lo que salió está en [docs/auditoria.md](docs/auditoria.md).
- **Una descripción de imagen vacía pasaba la validación.** El modelo de imagen se inventó a dos personas en un tren para una lección de equipos de protección. Ahora Pydantic la rechaza.
- **La respuesta correcta caía en la segunda opción en 8 de 15 preguntas.** Pedirlo en el prompt no bastó, así que la posición la reparte el código.
- **El demuxer `concat` de ffmpeg y la última diapositiva.**
  - El truco de repetir la última imagen, que recomiendan muchas guías, alargaba el vídeo 30 segundos.
  - Sin el truco, en una lección el vídeo se quedaba 3 segundos corto.
  - La solución fue alargar la última imagen con `tpad` y cortar a la duración exacta de la narración.
- **Las lecciones prometían cosas que el curso no hacía.**
  - La primera versión anunciaba una «lección siguiente» que no existía. Se arregló pasando el temario completo a cada lección.
  - En el primer curso de ejemplo, una lección hablaba de una evaluación con fotografía que el test no tiene. En el actual, un objetivo pedía señalar riesgos en un plano que no existe. Esto no lo detecta el código, solo la revisión.
- **El vídeo no seguía por donde iba, y solo se vio en un Moodle real.**
  - Probé el paquete SCORM y las preguntas en un Moodle 5.3.2. Las notas, el aprobado con 80, los subtítulos y las 15 preguntas salieron bien, pero al volver a una lección el vídeo empezaba desde el principio. Está arreglado y tiene su test. El detalle está en las [notas de pruebas](docs/notas-pruebas.md).
  - Moodle pone por defecto la nota de la mejor lección: con 80, 100 y 40 llega un 100 aunque haya una suspensa. Se cambia en la actividad, eligiendo la media.

## Qué haría después

1. **Probar el paquete SCORM en la plataforma que use la empresa.** Solo lo he probado en Moodle.
2. **Cronometrar la revisión con una persona de formación.** La app ya lleva el cronómetro. Ese es el tiempo que de verdad decide si se llega a las 24 horas.
3. **Probar los cursos con documentos con los de una empresa de verdad.** Hasta ahora solo los he medido con una inventada, y sus normas están pensadas para que no se adivinen.
4. **Usuarios y registro de quién aprueba qué** en la app de revisión, si la usara más de una persona.

## Puesta en marcha

Necesitas Python 3.11, [uv](https://docs.astral.sh/uv/) y ffmpeg (en Windows: `winget install Gyan.FFmpeg`).

```powershell
python -m uv sync
copy .env.example .env    # y rellena ANTHROPIC_API_KEY, CLOUDFLARE_ACCOUNT_ID y CLOUDFLARE_API_TOKEN
python -m uv run pytest   # 238 tests, sin red: los proveedores son simulados
```

| Orden | Qué hace |
|---|---|
| `minicursos todo --tema "..." --publico "..."` | Genera el curso entero y apunta el tiempo de reloj |
| `minicursos continuar salida/<curso>` | Termina un curso que se quedó a medias sin repetir lo hecho |
| `minicursos revisar` | Abre la app de revisión en el navegador |
| `minicursos exportar salida/<curso>` | Exporta lo aprobado: web, Moodle XML y SCORM 1.2. Con `--vista-previa` saca un borrador con todo, marcado como tal |
| `minicursos observar salida/<curso>` | Tiempos, fallos y coste de cada modelo; con `--html archivo`, en una página |
| `minicursos generar`, `probar-test`, `voz`, `imagenes`, `video` | Cada fase por separado |
| `--simulado` | En `todo`, `continuar`, `generar`, `probar-test`, `voz` e `imagenes`: lo mismo sin red ni gasto, con respuestas de prueba |

Las órdenes se ejecutan con `python -m uv run`, por ejemplo `python -m uv run minicursos revisar`.

La app tiene también un modo simulado, para enseñarla sin claves.

Las claves solo viven en `.env`, que no se sube al repositorio. El registro y la app tachan cualquier clave que aparezca en un mensaje de error. La app solo escucha en el propio ordenador.

## Licencia

El código está bajo licencia [MIT](LICENSE).
