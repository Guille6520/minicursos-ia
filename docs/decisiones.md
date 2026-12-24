# Por qué elegí cada herramienta

Apunto cada decisión cuando la tomo, con las cifras y los enlaces que la justificaron. Las fechas son de cuando lo consulté o lo medí.

## Python 3.11 y uv

- **uv** gestiona el entorno y las dependencias con un solo archivo de bloqueo (`uv.lock`). La CI instala exactamente lo mismo que yo en local con `uv sync --locked`, y en segundos.
- **Python 3.11** porque trae `tomllib` de serie (leo los precios de un TOML sin dependencias extra) y porque todas las librerías que uso lo soportan.

## Pydantic para todo lo que genera el modelo

- Lo que sale de un modelo de lenguaje no es fiable por defecto. Con Pydantic, las reglas del curso (3 lecciones, 5 preguntas, 4 opciones, entre 320 y 520 palabras, puntos clave de 90 caracteres como mucho) viven en código y no dependen de que el modelo haga caso al prompt.
- Uso además la salida estructurada de la API de Claude (`output_config.format`), que garantiza que la respuesta es un JSON con la forma del esquema. Lo que ese formato no admite (mínimos, máximos, número de palabras) lo vuelve a comprobar Pydantic. Si falla, reintento una vez enseñándole al modelo su respuesta y el error.

## Claude Haiku 5.5 para el texto

Precios oficiales por millón de tokens, consultados el 18 de diciembre de 2026 en https://platform.claude.com/docs/en/about-claude/pricing:

| Modelo | Entrada | Salida |
|---|---|---|
| Haiku 5.5 | 0,10 $ | 0,50 $ |
| Sonnet 5.5 | 2 $ | 10 $ |
| Opus 5.5 | 4 $ | 20 $ |

- Con Haiku, el texto de un curso completo (temario, 3 lecciones y 3 tests) me costó 0,0087 € y 80 segundos en el primer curso, el 18 de diciembre. La calidad es buena para un borrador que luego revisa una persona.
- **Dónde merecería la pena un modelo mejor:** en las preguntas del test, que es donde un error se nota más. Lo dejo configurable (`CLAUDE_MODELO_TEST`). Lo probé con Sonnet 5.5 y no resolvió el problema que tenía (la opción correcta suele ser la más larga), mientras que los tres tests pasaron de unos 0,003 € a 0,054 €. Por eso sigo con Haiku y marco esas preguntas para la revisión humana.
- **Haiku también para la prueba del test** (`CLAUDE_MODELO_REVISOR`). Usar otro modelo como alumno tenía sentido para que no compartiera los sesgos del que escribe el test, así que lo probé con Sonnet 5.5. Dio exactamente el mismo resultado que Haiku en las 30 respuestas y costó 0,023 € en vez de 0,0011 €, unas 20 veces más.
- **Esfuerzo bajo** (`CLAUDE_ESFUERZO=low`): Haiku 5.5 siempre piensa antes de responder y ese pensamiento se cobra como tokens de salida. Para borradores, pensar poco basta.

## Cloudflare Workers AI, flux-1-schnell, para las imágenes

- Cloudflare da 10.000 neuronas gratis al día (https://developers.cloudflare.com/workers-ai/platform/pricing/). Una imagen de 1024×1024 con `flux-1-schnell` a 4 pasos gasta unas 58 neuronas (unos 0,0006 $ a precio de lista), así que las 16 imágenes de un curso (unas 920 neuronas) entran de sobra en la capa gratuita.
- Los otros modelos de imagen del catálogo (`flux-2-*`, `phoenix-1.0`, `lucid-origin`) dan más calidad, pero los de Leonardo gastan unas 40 veces más por imagen. Para ilustrar un curso interno, schnell basta.
- En el primer curso, las 4 imágenes tardaron entre 1,9 y 5,9 segundos cada una y gastaron 230 neuronas en total.
- **Lo que admite de verdad:** en Cloudflare, schnell solo acepta `prompt` y `steps`. Si le paso `width`, `height` o `seed` responde con un 400, y siempre devuelve un JPEG de 1024×1024. Por eso la interfaz `generar_imagen` no pide tamaño: el proveedor mide la imagen que llega y con eso se calcula el coste. El encuadre para el vídeo lo resuelvo yo al montar las diapositivas.
- **Sin semilla no hay imágenes reproducibles.** Cada regeneración da una imagen distinta; si una sale bien, hay que guardarla.
- **No sabe dibujar posturas.** En la primera prueba, la imagen de "manipulación segura de cargas" enseñaba a levantar una caja girando la espalda y la de riesgos ponía a un operario delante de una carretilla en marcha (`docs/img/imagenes-primer-intento.jpg`). Pedir en el prompt "safe working practices shown correctly" no sirvió. Lo que hice fue cambiar lo que se pide: escenas sin nadie haciendo una tarea que pueda hacerse mal (el entorno, el material, el equipo de protección, personas quietas a distancia segura). La revisión humana sigue siendo necesaria para esto.

## Edge TTS para la voz, con Deepgram aura-2-es como alternativa

| Opción | Castellano | Coste de un curso (unos 8.000 caracteres) | Pegas |
|---|---|---|---|
| Edge TTS (https://github.com/rany2/edge-tts) | Voces es-ES: Elvira, Alvaro, Ximena | Gratis, sin cuenta | No es oficial: usa el servicio de lectura en voz alta de Edge sin respaldo de Microsoft. Puede fallar o bloquear si se abusa |
| `@cf/deepgram/aura-2-es` en Cloudflare | Sí, por el nombre y las voces, aunque la página no lo dice expresamente | 0,030 $ por 1.000 caracteres, unos 0,24 $. Gasta unas 21.800 neuronas, más del doble de lo gratuito al día | De pago a partir de la capa gratuita |

- En el primer curso, las 3 lecciones (7.013 caracteres, unos 8 minutos de audio) se narraron con Edge en 91 segundos y gratis. Con aura-2-es ese mismo curso habría costado unos 0,21 $ (19.100 neuronas: casi el doble de la capa gratuita de un día).
- Elegí Edge TTS por defecto porque es gratis y suena natural en castellano, y dejé aura-2-es detrás de la misma interfaz (`PROVEEDOR_VOZ`) por si Edge falla o hace falta un proveedor con contrato.
- `melotts`, que antes estaba en Workers AI, ya no tiene página en el catálogo, así que lo descarté.

## mutagen para medir los audios

- Para sincronizar cada diapositiva con su narración necesito la duración exacta de cada MP3. mutagen la lee en Python puro, sin depender de ffmpeg, y así los tests corren en la CI sin instalar nada más.

## Audio por diapositiva, no por lección

- Genero un MP3 por diapositiva y luego los uno con una pausa de 0,6 segundos. Así sé exactamente cuánto dura cada diapositiva y el vídeo cambia en el momento justo, sin tener que deducirlo de subtítulos.
- Edge y aura-2-es devuelven exactamente el mismo formato (MPEG-2 capa III, 24 kHz, 48 kbps, mono, sin cabeceras), así que unir pistas es concatenar bytes, y el silencio de las pausas lo fabrico con tramas vacías del mismo formato. No necesito ffmpeg para la voz.
- Como Edge puede devolver un audio cortado sin dar error, compruebo la velocidad de lectura: lee unos 15 caracteres por segundo, y si una pista sale a más de 30, la generación se para.

## Diseño del curso

- **Cada sección de una lección es una diapositiva.** El texto de la sección es lo que se narra y sus puntos clave lo que se ve. Así la voz y el vídeo salen del mismo dato y no se desincronizan.
- **La posición de la respuesta correcta la reparto en código**, porque el modelo la ponía en la segunda opción en 8 de 15 preguntas y pedirles lo contrario no bastó.

## Medición del coste

- **Precios en `config/precios.toml`, cada uno con su fuente y su fecha.** Si un modelo no tiene precio, la llamada falla antes de hacerse en vez de inventarse un coste.
- **Euros con el tipo de referencia del BCE** (1 € = 1,0704 $ el 18 de diciembre de 2026), apuntado con su fecha.
- **Cada llamada se guarda en `llamadas.jsonl` en cuanto termina**, también las fallidas. Si el proceso se corta a medias, lo ya gastado no se pierde del informe.

## Vídeo con Pillow y ffmpeg, sin modelos de vídeo

- **Pillow dibuja las diapositivas** a 1280×720: la imagen a sangre, un degradado oscuro para que se lea el texto, el título y los puntos clave. Con Segoe UI en Windows y DejaVu en Linux, que tienen tildes y eñes.
- **ffmpeg 9.1** (instalado con `winget install Gyan.FFmpeg`) las monta con su narración en un MP4 H.264 + AAC. La imagen se acerca o se aleja despacio y cada punto entra por separado. Tiene un precio: con tres vídeos a la vez, montar cada uno tarda unos 28 segundos; sin movimiento eran unos 23.
- **Los modelos de vídeo no me hacían falta.** Para un curso de formación interesa que el texto clave se lea bien y que cambie justo cuando cambia la narración. Eso lo da un montaje determinista, gratis y repetible; un modelo de vídeo sería caro, lento y dibujaría las mismas posturas incorrectas que el de imagen.
- **La duración de cada diapositiva sale de la pista de audio que la narra** (más la pausa de 0,6 s), no de subtítulos ni de estimaciones.
- **Lo que me costó en la primera versión**: el demuxer `concat` no respeta del todo la duración de la última imagen. Ahora cada diapositiva es su propio trozo de vídeo, con sus fotogramas contados desde el principio de la lección para que los redondeos no se acumulen.
- **La sincronía se prueba con fotogramas**: un test monta diapositivas de colores y mira el color justo antes y después de cada cambio, y que un punto no aparezca antes de tiempo. La CI instala ffmpeg para ejecutarlo.
- **Subtítulos:** Edge devuelve cuándo dice cada frase. Con proveedores que no lo dan, reparto el tiempo de cada diapositiva según lo larga que es cada frase, y vuelve a cuadrar en la siguiente.

## Revisión humana con Streamlit

- **Streamlit** (1.68) porque la app de revisión es una herramienta interna: me da audio, vídeo, formularios y tablas en Python, sin escribir frontend. Si el producto creciera, la parte de revisión la haría en la plataforma de formación de la empresa; la lógica (`revision.py`, `generacion/regenerar.py`) no depende de Streamlit.
- **Cada pieza tiene su estado** (pendiente o aprobada) en `revision.json`, junto al curso. Las piezas son el temario, la portada y, por lección, el texto, la práctica, el test, las imágenes, la voz y el vídeo: 20 en un curso de 3 lecciones.
- **Una pieza cada vez.** La primera versión lo enseñaba todo junto y revisar cansaba. Ahora, al aprobar una, pasa sola a la siguiente.
- **La aprobación guarda una huella** del texto o del archivo aprobado. Si ya no coincide, no se exporta.
- **Un cronómetro** apunta cuánto dura la revisión, que es el dato que me falta para hablar de 24 horas.
- **Lo que más pensé fueron las dependencias.** Si edito el texto de una lección, su narración ya no dice lo mismo y su vídeo tampoco: quedan "desactualizadas" y la app no deja aprobarlas hasta regenerarlas. El test de esa lección no se regenera solo, pero vuelve a pendiente con un aviso para que alguien compruebe que las preguntas siguen cuadrando. Un cambio de imagen o de voz desactualiza el vídeo; uno de temario, toda la voz y todos los vídeos.
- **Las ediciones pasan por las mismas reglas que lo que genera el modelo** (palabras por lección, puntos clave cortos, cuatro opciones distintas). Si no cumplen, no se guardan y la app dice por qué.
- **Regenerar admite indicaciones** ("frases más cortas", "más ejemplos de carretillas") que se añaden al prompt. Una imagen se corrige editando su descripción y regenerando.
- **El temario no se regenera, solo se edita**: un temario nuevo cambiaría las lecciones de arriba abajo, y eso ya es otro curso.
- **Las regeneraciones pasan por el mismo registro de coste.** El informe enseña lo que ha costado el curso hasta ese momento, revisión incluida.
- **La app genera también cursos nuevos** desde la barra lateral, y tiene un modo simulado para enseñarla sin claves ni gasto.
- **La creación de proveedores está en un solo sitio** (`proveedores/fabrica.py`), para que la CLI y la app generen con los mismos modelos.

## Exportación: web estática, Moodle XML y SCORM 1.2

- **Solo sale lo aprobado.** Sin el temario aprobado no se exporta nada; una lección sale si su texto está aprobado, y dentro de ella solo la imagen, la narración, el vídeo y el test que también lo estén. Lo que se queda fuera se dice al exportar.
- **Web estática**: un índice, una página por lección y una guía para imprimir. El test va de pregunta en pregunta y se corrige en el navegador. Se puede abrir con doble clic o colgar en cualquier servidor.
- **XML de Moodle** con las preguntas aprobadas, una categoría por lección, porque es el formato de importación de preguntas más extendido en las plataformas que usan las empresas.
- **SCORM 1.2** porque es la versión que aceptan prácticamente todos los LMS. Las mismas páginas de la web estática buscan la API de SCORM: si la encuentran, marcan la lección como completada o, si hay test, apuntan la nota (aprobado con 4 de 5). Un SCO por lección. Lo he comprobado con tests del manifiesto y del paquete, y en un Moodle 5.3.2 real. En otros LMS no lo he probado.

## Prueba del test con otro modelo

- **Dos pasadas por test:** sin la lección y con ella. La primera dice si la pregunta se acierta sin haberla leído; la segunda, si la clave está bien puesta. Las dos ven las preguntas y las opciones, nunca la solución ni la explicación.
- **Aviso y no filtro.** Con cuatro opciones, acertar una pregunta suelta sin la lección puede ser suerte (una de cada cuatro). Por eso marco la pregunta y decide quien revisa. Si se aciertan las cinco, el aviso es uno solo para todo el test, para que cinco avisos iguales no tapen los demás.
- **La prueba va con el test que se probó.** Guardo una huella del test junto a las respuestas. Si después se edita, la app dice que la prueba es de una versión anterior y ofrece repetirla. Si se regenera, la prueba se repite sola.
- **No cambia el estado de revisión.** Probar un test no lo cambia, así que no lo devuelve a pendiente.

## Generación en paralelo

- **Las lecciones, en serie.** Cada lección recibe las anteriores para no repetirlas, así que no puede empezar antes de que acabe la previa. Todo lo demás depende de una sola lección y arranca en cuanto existe.
- **Hilos y no asyncio.** Los proveedores ya eran funciones normales y las llamadas pasan casi todo el tiempo esperando a la red, así que bastan hilos. No he tenido que tocar ningún proveedor.
- **Solo el hilo principal toca el curso.** Los hilos hacen las llamadas y devuelven el resultado; el principal lo añade y guarda `curso.json`. Así nunca hay dos escrituras a la vez. El registro de llamadas sí lo comparten, y por eso lleva un cerrojo.
- **Por defecto.** Con `--en-serie` va de una en una, y un test comprueba que las dos formas dan el mismo curso con las mismas llamadas.
- **Si algo falla a medias, no se tira lo hecho.** Espero a las llamadas que ya estaban en marcha, porque se van a cobrar igual, y `minicursos continuar` termina lo que falte.

## Observabilidad sin servicios externos

- **Todo sale de `llamadas.jsonl`**, que ya existía. No hace falta montar nada para ver la cascada, los percentiles y los fallos de un curso.
- **El cuello de botella es lo que corre solo.** Sumar segundos engaña cuando hay varias llamadas a la vez; lo que retrasa el curso es el tiempo en que solo queda una en marcha.
- **OpenTelemetry es opcional** (`uv sync --extra otel`), con los nombres de atributos `gen_ai.*`, para quien ya tenga un panel. No mando prompts ni textos.
