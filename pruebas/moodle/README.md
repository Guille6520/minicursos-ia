# Probar un curso en un Moodle real

Monta en este ordenador un Moodle 5.3.2 con [moodle-docker](https://github.com/moodlehq/moodle-docker), el entorno de pruebas del equipo de Moodle. Solo escucha en `localhost`.

Hacen falta Docker arrancado, algo más de 1 GB de descarga y bash (en Windows, el de Git).

```bash
bash pruebas/moodle/montar.sh <carpeta de trabajo> <curso_scorm12.zip> <preguntas_moodle.xml>
```

La carpeta de trabajo tiene que estar fuera del repositorio. Ahí quedan Moodle y `claves.env`, con contraseñas al azar para `admin` y `alumno`. Si el puerto 8000 está ocupado, pon `PUERTO=8001` delante. Al repetir la orden se crea el curso otra vez, sin las notas anteriores.

## Qué mirar

Entra como `alumno`, abre la actividad que indica el script y prueba esto:

1. Se abren las tres lecciones, y cada vídeo se ve con subtítulos.
2. Con 3 aciertos de 5, la lección sale suspensa; con 4, aprobada.
3. Repite el test con menos aciertos: el aprobado se queda.
4. Para un vídeo a la mitad, sal y vuelve a entrar: sigue por donde iba.

Lo que Moodle ha guardado, con las preguntas importadas, sale con:

```bash
docker exec moodle-minicursos-webserver-1 php //tmp/prueba/resultado.php
```

## Un ajuste que conviene cambiar

Moodle pone por defecto la nota de la mejor lección. Con 80, 100 y 40, al libro de calificaciones llega un 100 aunque la tercera esté suspensa. En los ajustes de la actividad, el método de calificación por media («Average grade» en inglés) da un 73.

## Borrarlo todo

```bash
docker compose -p moodle-minicursos down -v
```
