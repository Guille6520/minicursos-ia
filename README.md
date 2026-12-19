# Minicursos con IA y revisión humana

Un minicurso de tres lecciones con texto, test, imágenes, voz y vídeo, generado en **3,7 minutos** por **0,01 €** y revisado por una persona antes de publicarse. Lo hice pensando en equipos de formación que hoy tardan más de un mes en sacar un curso.

Le doy al generador un tema y un público, por ejemplo «Prevención de riesgos en almacén» para operarios nuevos, y me devuelve un minicurso de tres lecciones. Cada curso incluye:

- el temario;
- el texto de cada lección;
- un test con explicaciones;
- imágenes;
- narración en voz;
- un vídeo por lección.

Ninguna pieza se publica sin que una persona la apruebe, y cada llamada a un modelo queda medida en tokens, segundos y euros.

![Recorrido por la app de revisión](docs/img/recorrido.gif)

## Qué problema resuelve

Producir un curso de formación lleva más de un mes en muchas empresas: guion, revisión, locución, vídeo y montaje en la plataforma. Quería comprobar si se puede bajar a 24 horas sin perder el control de lo que se publica, y con el coste medido en lugar de estimado.

El curso de ejemplo de este repositorio se generó entero en **3,7 minutos** y costó **0,0104 €** a precio de lista. Así, de las 24 horas casi todo el tiempo queda para lo que no se debe automatizar: que una persona lea, corrija y apruebe.

- **Curso de ejemplo:** [ejemplos/prevencion-riesgos-almacen](ejemplos/prevencion-riesgos-almacen). Incluye la web exportada, las preguntas para Moodle, el informe de coste y el registro de cada llamada.
- **Verlo en el navegador:** https://guille6520.github.io/minicursos-ia/ejemplos/prevencion-riesgos-almacen/web/
- **Un trozo de la lección 2, con su narración:** [docs/video/leccion-2-recorte.mp4](docs/video/leccion-2-recorte.mp4)

## Cómo funciona

```mermaid
flowchart LR
    A["Tema y público"] --> B["Temario<br/>Claude Haiku 5.5"]
    B --> C["3 lecciones<br/>Claude Haiku 5.5"]
    C --> D["3 tests<br/>Claude Haiku 5.5"]
    C --> E["Narración por diapositiva<br/>Edge TTS"]
    B --> F["Portada e imágenes<br/>flux-1-schnell en Cloudflare"]
    C --> F
    E --> G["Vídeo por lección<br/>Pillow + ffmpeg"]
    F --> G
    D --> H{"Revisión humana<br/>app en Streamlit"}
    G --> H
    H -- "editar o regenerar" --> H
    H -- "solo lo aprobado" --> I["Web estática<br/>Moodle XML<br/>SCORM 1.2"]
    B -.-> R[("Registro de cada llamada<br/>tokens, segundos, euros")]
    C -.-> R
    D -.-> R
    E -.-> R
    F -.-> R
```

- **Texto.** Claude genera el temario, las lecciones y los tests como JSON con salida estructurada. Pydantic comprueba las reglas del curso: 3 lecciones, de 320 a 520 palabras cada una, 5 preguntas con 4 opciones y puntos clave cortos. Si la respuesta no cumple, se reintenta una vez enseñándole al modelo el error.
- **Diapositivas.** Cada sección de una lección es una diapositiva. Su texto es lo que se narra y sus puntos clave lo que se ve, así que voz y vídeo salen del mismo dato.
- **Voz.** Se genera un MP3 por diapositiva. Así sé exactamente cuánto dura cada una, y el vídeo cambia de diapositiva en el momento justo.
- **Vídeo.** Pillow dibuja las diapositivas y ffmpeg las monta con la narración, sin modelos de vídeo. La sincronía se comprueba fotograma a fotograma en los tests.
- **Revisión.** En la app de revisión cada pieza se aprueba, se edita o se regenera, y se pueden añadir indicaciones. Si cambia el texto de una lección, su voz y su vídeo quedan desactualizados y no se pueden aprobar hasta regenerarlos.
- **Exportación.** Solo sale lo aprobado: una web estática, las preguntas en XML de Moodle y un paquete SCORM 1.2 que comunica la nota del test al LMS.

Cada proveedor está detrás de una interfaz pequeña (`generar_texto`, `generar_imagen`, `generar_voz`). Para cambiar de modelo basta con tocar el `.env`.

## Coste y tiempo de un curso real

Generé el curso de ejemplo de principio a fin con `minicursos todo` el 18 de diciembre de 2026. Las cifras de la tabla salen de [informe_generacion.json](ejemplos/prevencion-riesgos-almacen/informe_generacion.json); cada llamada, una por línea, está en [llamadas.jsonl](ejemplos/prevencion-riesgos-almacen/llamadas.jsonl).

| Pieza | Modelo | Llamadas | Segundos | Coste |
|---|---|---|---|---|
| Temario, 3 lecciones y 3 tests | Claude Haiku 5.5 | 8 (una repetida) | 72,52 | 0,00807 € |
| Narración (15 diapositivas, 6.710 caracteres) | Edge TTS | 15 | 92,75 | 0 € |
| Portada y 3 imágenes | flux-1-schnell | 4 | 15,73 | 0,00237 € a precio de lista |
| 3 vídeos | ffmpeg, en local | 3 | 34,80 | 0 € |
| **Total** | | **30** | **215,80** | **0,01044 €** |

En la revisión regeneré las 15 voces y los 3 vídeos: 18 llamadas más, 96 segundos y 0 €. Por eso `llamadas.jsonl` tiene 48 líneas, las 30 de la generación y esas 18.

- **Tiempo de reloj** de principio a fin: **3,7 minutos**. Es algo más que la suma de las llamadas por el trabajo local entre ellas.
- **La llamada repetida:** la lección 2 salió con 270 palabras, Pydantic la rechazó y el reintento ya cumplía. Ese intento fallido costó 0,0007 € y está en el informe.
- **Las imágenes:** gastaron 230 neuronas. Las primeras 10.000 de cada día son gratis en Cloudflare, así que en la práctica el curso costó **0,0081 €**.
- **Revisión:** la hice en la app. Corregí una evaluación que la lección prometía y el test no hacía, un «una palé», una frecuencia de repaso dada como norma general y las 8 preguntas en las que la respuesta correcta se delataba por larga. Regenerar las voces y los vídeos afectados llevó 96 segundos y no costó nada. Lo que cambié está en [revision.json](ejemplos/prevencion-riesgos-almacen/revision.json).
- **Lo que no he medido:** el tiempo de la persona que revisa. Un curso así se lee en un rato, pero no lo he cronometrado con nadie ajeno al proyecto.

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
  - En contra: no es oficial, así que dejé **Deepgram aura-2-es** detrás de la misma interfaz (`PROVEEDOR_VOZ=cloudflare`). Con aura-2-es la narración de este curso habría costado unos 0,20 $.
- **Sin modelo de vídeo.** Para un curso interesa que el texto clave se lea bien y cambie justo cuando lo dice la voz. Un montaje con ffmpeg lo consigue gratis y siempre igual; un modelo de vídeo sería caro, lento y dibujaría las mismas posturas incorrectas que el de imagen.

## Qué no funcionó

Los detalles y las cifras están en [docs/notas-pruebas.md](docs/notas-pruebas.md).

- **Las imágenes enseñaban a hacerlo mal.**
  - Lo que pasó: en la primera prueba, la imagen de «manipulación segura de cargas» mostraba a alguien levantando una caja girando la espalda y con zapatos de calle. Otra ponía a un operario delante de una carretilla en marcha.
  - Lo que no sirvió: pedir «prácticas seguras» en el prompt.
  - Lo que sí: pedir escenas en las que nadie haga una tarea que se pueda hacer mal (el entorno ordenado, el equipo de protección, el material).
  - El antes y el después están en [docs/img](docs/img).
- **La respuesta correcta se delata por ser la más larga.**
  - Pasó en 12 de 15 preguntas con Haiku y en 13 de 15 con Sonnet, aunque el prompt lo prohíbe.
  - No lo he resuelto con el modelo: el código marca esas preguntas y quien revisa las corrige. En el curso de ejemplo hubo que corregir 8.
- **La respuesta correcta caía casi siempre en la segunda opción.** Pedirlo en el prompt no bastó, así que la posición la reparte el código.
- **El demuxer `concat` de ffmpeg y la última diapositiva.**
  - El truco de repetir la última imagen, que recomiendan muchas guías, alargaba el vídeo 30 segundos.
  - Sin el truco, en una lección el vídeo se quedaba 3 segundos corto.
  - La solución fue alargar la última imagen con `tpad` y cortar a la duración exacta de la narración.
- **Las lecciones prometían cosas que el curso no hacía.**
  - La primera versión anunciaba una «lección siguiente» que no existía. Se arregló pasando el temario completo a cada lección.
  - En el curso de ejemplo, una lección hablaba de una evaluación con fotografía que el test no tiene. Esto no lo detecta el código; lo detectó la revisión humana.
- **SCORM 1.2 sin probar en un LMS real.**
  - Lo comprobado: el manifiesto y el paquete con tests, y las páginas en el navegador con una API de SCORM simulada (con 4 de 5 aciertos apunta un 80 y «passed»).
  - Lo que falta: probarlo en un Moodle de verdad.

## Qué haría después

1. **Probar el paquete SCORM en un Moodle real** y en la plataforma que use la empresa.
2. **Cronometrar la revisión con una persona de formación.** Ese es el tiempo que de verdad decide si se llega a las 24 horas.
3. **Un segundo modelo que revise el test** antes que la persona: que responda las preguntas sin ver la solución. Si acierta sin leer la lección, la pregunta es demasiado obvia.
4. **Documentos de la empresa como fuente** (su evaluación de riesgos, sus procedimientos), para que las lecciones citen sus normas en vez de remitir a ellas.
5. **Generar en paralelo** la voz, las imágenes y los vídeos de las tres lecciones. Según mis cuentas, el tiempo de reloj bajaría a unos 2 minutos: el texto (72 segundos) seguiría siendo la parte más lenta.
6. **Usuarios y registro de quién aprueba qué** en la app de revisión, si la usara más de una persona.

## Puesta en marcha

Necesitas Python 3.11, [uv](https://docs.astral.sh/uv/) y ffmpeg (en Windows: `winget install Gyan.FFmpeg`).

```powershell
python -m uv sync
copy .env.example .env    # y rellena ANTHROPIC_API_KEY, CLOUDFLARE_ACCOUNT_ID y CLOUDFLARE_API_TOKEN
python -m uv run pytest   # 83 tests, sin red: los proveedores son simulados
```

| Orden | Qué hace |
|---|---|
| `minicursos todo --tema "..." --publico "..."` | Genera el curso entero y apunta el tiempo de reloj |
| `minicursos revisar` | Abre la app de revisión en el navegador |
| `minicursos exportar salida/<curso>` | Exporta lo aprobado: web, Moodle XML y SCORM 1.2 |
| `minicursos generar`, `voz`, `imagenes`, `video` | Cada fase por separado |
| `--simulado` | Todo lo anterior sin red ni gasto, con respuestas de prueba |

Las órdenes se ejecutan con `python -m uv run`, por ejemplo `python -m uv run minicursos revisar`.

La app tiene también un modo simulado, para enseñarla sin claves.

## Estructura

```
src/minicursos/
  proveedores/     Claude, Cloudflare, Edge y los simulados, detrás de la misma interfaz
  generacion/      temario, lecciones, tests, voz, imágenes, regeneración por pieza
  esquemas.py      las reglas del curso, en Pydantic
  registro.py      el registro de cada llamada y el informe de coste
  revision.py      estados de revisión y dependencias entre piezas
  video.py         diapositivas con Pillow y montaje con ffmpeg
  exportar.py      web estática, Moodle XML y SCORM 1.2
  app.py           la app de revisión en Streamlit
config/precios.toml  precios oficiales con su fuente y fecha
ejemplos/            un curso real, aprobado y exportado
docs/                decisiones, notas de las pruebas, capturas y un recorte de vídeo
```

Las claves solo viven en `.env`, que no se sube al repositorio. El registro tacha cualquier clave que aparezca en un mensaje de error antes de escribirlo en disco.
