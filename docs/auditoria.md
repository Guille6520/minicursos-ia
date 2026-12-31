# Auditoría del proyecto (23 de diciembre de 2026)

Repasé el proyecto con cuatro revisores de IA (seguridad, fallos, coherencia y accesibilidad de la web) y comprobé cada hallazgo en el código antes de tocar nada. Esto es lo que salió.

## Seguridad

| Hallazgo | Qué hice |
|---|---|
| Una pieza aprobada seguía aprobada aunque su contenido cambiara fuera de la app | La aprobación guarda una huella del contenido y deja de valer si no coincide |
| La app escuchaba en toda la red local y no pide usuario | Solo escucha en `localhost` |
| Un `curso.json` manipulado podía hacer que se exportara un archivo de fuera de la carpeta | Las rutas se comprueban y tienen que estar dentro del curso |
| Las preguntas iban a Moodle sin escapar el HTML | Escapado, y sin caracteres de control que rompan el XML |
| El identificador de la cuenta de Cloudflare y los errores de la app no se tachaban | Se tachan igual que las claves |
| Un `ffmpeg.exe` dejado en la carpeta actual se habría ejecutado | Se ignora |
| La CI tenía más permisos de los necesarios y acciones sin fijar | Solo lectura y versiones fijadas por SHA |

No encontré claves ni datos de la cuenta en los archivos ni en el historial de git.

Pillow 13.0.0 tiene un aviso, CVE-2026-137940, sobre `ImageMath`. No uso ese módulo y, cuando lo miré, no había versión corregida.

## Fallos

- Si algo fallaba a medias en paralelo, se perdía lo que ya estaba pagado. Ahora se guarda y se puede continuar.
- Rehacer voces o imágenes vaciaba la lista antes de empezar: un corte dejaba el curso sin ninguna.
- Volver a generar un curso pisaba uno ya revisado sin avisar.
- Se podía montar y aprobar un vídeo con la narración antigua.
- Si fallaba la prueba de un test recién regenerado, el test nuevo seguía figurando como aprobado.
- Un corte de red al conectar con Edge o Cloudflare no se reintentaba.
- Repetir un test en el LMS podía bajar la nota y quitar un aprobado.
- Al exportar sin tests aprobados se quedaba el XML de Moodle de la vez anterior.
- Una descripción de imagen vacía pasaba la validación.

## Lo que sobraba

Quité la orden `prueba-registro`, una lista de variables que nadie leía, una función que solo usaban los tests y las comprobaciones de sincronía que estaban en el código de producción. La generación en paralelo pasa a ser la normal.

## La web del curso

No había subtítulos, el resultado de cada pregunta se veía solo por el color, el progreso se perdía al cerrar y en el móvil los botones eran pequeños. Está todo corregido en la versión nueva.

## Lo que queda

- Probar el paquete SCORM en otro LMS. En Moodle 5.3.2 ya está probado: [notas de pruebas](notas-pruebas.md).
- Probar las trazas contra un colector de OpenTelemetry real.
- El curso de ejemplo publicado es anterior a la práctica y a las imágenes por sección. Lo exporté con la web nueva sin cambiar su contenido.
- El `curso.json` del ejemplo no se puede volver a exportar desde `ejemplos/`, porque ahí solo están los archivos que usa la web.
- Los tests se siguen acertando casi siempre sin leer la lección: 14 de 15 también en el curso ampliado.
