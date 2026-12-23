# Especificación: lo que falta en `version-mejorada`

Borrador del 23 de diciembre de 2026, pendiente de aprobar. Hasta entonces no se toca código.

Trabajo directamente sobre `version-mejorada`, con un commit o más por punto. No subo nada, no gasto API y no apruebo piezas por nadie hasta tener un sí.

## Bloque A

### 1. Avisos de longitud en los tests

En el curso de ejemplo la correcta es la más corta en 9 de 15 preguntas (10 contando un empate) y nunca es la más larga. Elegir siempre la más corta acierta 9 sin leer nada; al azar serían unas 4.

- **Por pregunta:** el aviso contrario al que ya existe, con el mismo margen. Hoy salta si la correcta mide más de 1,25 veces la media de las otras; el nuevo, si mide menos de 1/1,25. En el ejemplo no saltaría en ninguna: la más extrema se queda en 0,82.
- **Del conjunto:** salta si la correcta es la más larga, o la más corta, en 8 o más de 15 preguntas. Los empates no cuentan. El corte se calcula con la binomial (1 de cada 4) según cuántas preguntas haya: es el primero que por azar sale menos del 2,5 % de las veces en cada sentido.

| Preguntas de 15 | Por azar, en un sentido | En cualquiera de los dos, como mucho |
|---|---|---|
| 7 o más | 5,7 % | 11,3 % |
| **8 o más** | **1,7 %** | **3,5 %** |
| 9 o más | 0,4 % | 0,8 % |

- **Dónde se ve:** en la app, en la revisión de cada test y en «Ver y exportar». En la línea de comandos, en `generar`, `probar-test` y `todo`, que hoy no enseña ningún aviso. Los textos salen de `calidad.py` en los dos sitios.
- **Tests:** patrón de largas, patrón de cortas, reparto normal, empates, el corte exacto (7 no avisa y 8 sí) y que la app y la línea de comandos dan el mismo aviso.
- **Después, la tabla de retoques:** opción actual, opción propuesta y longitudes, sin cambiar cuál es la correcta. Objetivo: entre 3 y 5 veces la más corta y otras tantas la más larga. No la aplico hasta que esté aprobada.
- **Al aplicarla**, los tests que cambien vuelven a pendiente. Repetir la prueba con otro modelo son 6 llamadas a Haiku, unos 0,001 €, y lo pregunto antes.

### 2. El coste de la revisión

- En el README y en `docs/notas-pruebas.md`: los 0,0172 € son generar (0,0131 €) y rehacer (0,0041 €). El coste de los diez revisores de IA no está medido y no entra en esa cifra.
- El primer párrafo del README cuenta las dos pasadas: primero revisores de IA y después yo, en una media hora calculada a ojo.

### 3. El tiempo del botón de generar

- La app lo lee de `docs/medidas-curso-ampliado/informe.json` (88,8 segundos de reloj), que es la única medida de un curso como los que genera ahora. El botón dirá «Generar (alrededor de un minuto y medio)». Si falta el archivo, no dice ningún tiempo.
- **Tests:** la app genera un curso simulado desde el formulario por la vía en paralelo y no por la de en serie; el texto del botón cambia si cambia la medida; y un fallo a mitad se ve en pantalla.

### 4. «¿Y un curso de varias horas?»

Sección corta en el README, en dos partes:

- **Medido:** lo que cuesta y tarda un curso de 3 lecciones, cuántos minutos de vídeo salen y la media hora de revisión, a ojo.
- **Extrapolado, y dicho así:** el coste de generar crece con las lecciones y sigue siendo bajo; el tiempo crece más, porque los textos se escriben uno detrás de otro; lo que manda es la revisión humana. Hoy el curso tiene siempre 3 lecciones, y no lo cambio.

### 5. Imagen de cabecera del README

Arriba ya hay una captura de la web, pero la app no aparece hasta más abajo. Propongo un GIF corto, de unos 15 segundos y menos de 2 MB: revisar una pieza en la app, aprobarla y abrir la lección en la web.

- Lo grabo con una copia temporal del curso de ejemplo. Los clics de aprobar no tocan la revisión de verdad.
- Sin tiempos ni costes a la vista, para que no caduque.
- Si pesa demasiado o se lee mal, dejo una captura doble de la app y la web.

## Bloque B, cuando dé el sí

### 6. Las 14 imágenes de sección del ejemplo

- **Coste:** 14 imágenes a 57,6 neuronas son 806 neuronas, 0,0083 € a precio de lista. Entran en las 10.000 gratis al día.
- **Orden:** propongo las 14 descripciones, se aprueban, genero las imágenes y las miro una a una. Las revisa una persona, se rehacen los 3 vídeos, se exporta y se actualizan las cifras.
- También miro las 4 actuales, porque salen dos cascos y dos pares de botas donde se pedía uno. Rehacer una cuesta 0,0006 €.
- **Aprobaciones:** quedan pendientes las imágenes, los vídeos y los textos de las tres lecciones. El texto que lee el alumno no cambia, pero la descripción de cada imagen se guarda con él.
- **Cifras:** el ejemplo suma generar, rehacer y añadir imágenes, así que no sirve como coste de un curso nuevo. Para eso está el curso ampliado: 0,0207 € y 89 segundos. En el README van separadas.

### 7. SCORM y preguntas en un Moodle real

- No hay Docker instalado. Propongo el [paquete oficial de Moodle para Windows](https://download.moodle.org/windows/), 284 MB, en el disco D y fuera del repo. Va sobre XAMPP, que ya no se mantiene: sirve para probar y nada más. Pregunto antes de descargarlo.
- **Se comprueba:** se importan el paquete y las preguntas, se abren las 3 lecciones, se ve el vídeo, la nota llega al libro de calificaciones, con menos de 80 sale no superado y el estado se mantiene al volver a entrar.
- Cada fallo se arregla con su test. En las notas quedan la versión, los pasos, el resultado y una captura.

## Bloque C, al acabar

### 8. Resumen para la entrevista

Una página en `salida/defensa-entrevista.md`, carpeta que git ya ignora. De cada pieza nueva: por qué está, qué alternativa descarté y su punto débil. Incluye la observabilidad, el tope de gasto, la aprobación ligada al contenido y continuar tras un fallo.

## Qué no cambia

El número de lecciones, los modelos, qué opción es la correcta y `main`.

## Cómo se comprueba

- `pytest` y `ruff` limpios al cerrar cada punto.
- Al final de cada bloque, cada cifra del README, las notas y la app contra su archivo.
- La web exportada, vista en móvil y en ordenador al acabar el bloque B.
- Lo que no se pueda comprobar se dice.
