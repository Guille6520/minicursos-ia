"""El curso entero, pero adelantando todo lo que no tiene que esperar a nada.

Las lecciones siguen saliendo una detrás de otra, porque cada una lee las anteriores
para no repetirlas. Lo demás arranca en cuanto tiene lo que necesita:

- el test, la voz y la imagen de una lección, en cuanto existe su texto;
- la prueba del test, en cuanto existe el test;
- el vídeo, en cuanto la lección tiene voz e imagen;
- la portada, en cuanto existe el temario.

Los hilos solo hacen las llamadas y devuelven el resultado. El curso lo toca únicamente
el hilo principal, así nunca hay dos hilos escribiendo curso.json a la vez.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from pathlib import Path

from minicursos.esquemas import Curso, Temario
from minicursos.generacion import prompts
from minicursos.generacion.curso import generar_leccion, generar_test, guardar_curso
from minicursos.generacion.imagenes import generar_imagen_pieza
from minicursos.generacion.prueba_test import probar_test
from minicursos.generacion.validado import generar_validado
from minicursos.generacion.voz import generar_voz_leccion
from minicursos.proveedores.fabrica import Proveedores
from minicursos.registro import Registro

# Hilos para las tareas del curso y, aparte, para las diapositivas de cada narración
HILOS = 8
HILOS_VOZ = 5


def generar_curso_paralelo(
    tema: str,
    publico: str,
    carpeta: Path,
    registro: Registro,
    proveedores: Proveedores,
    avisar: Callable[[str], None] = print,
) -> Curso:
    from minicursos.video import generar_video_leccion

    carpeta.mkdir(parents=True, exist_ok=True)
    curso = Curso(tema=tema, publico=publico)
    avisar("Temario")
    curso.temario = generar_validado(
        registro, "temario", proveedores.texto, Temario, prompts.SISTEMA,
        prompts.temario(tema, publico), max_tokens=8000,
    )
    guardar_curso(curso, carpeta)
    numeros = [x.numero for x in curso.temario.lecciones]

    pendientes: dict[Future, tuple[str, int]] = {}
    con_voz: set[int] = set()
    con_imagen: set[int] = set()

    with ThreadPoolExecutor(max_workers=HILOS) as grupo:

        def lanzar(tarea: str, numero: int, funcion, *args) -> None:
            pendientes[grupo.submit(funcion, *args)] = (tarea, numero)

        def foto() -> Curso:
            # Una copia para que el hilo lea el curso sin que el principal se lo cambie
            return curso.model_copy(deep=True)

        def lanzar_video_si_puede(numero: int) -> None:
            if numero in con_voz and numero in con_imagen:
                lanzar("vídeo", numero, generar_video_leccion, foto(), numero, carpeta, registro)

        lanzar(
            "imagen", 0, generar_imagen_pieza, "portada",
            curso.temario.descripcion_portada, carpeta, registro, proveedores.imagen,
        )
        lanzar("lección", numeros[0], generar_leccion, foto(), numeros[0], registro,
               proveedores.texto)

        try:
            while pendientes:
                hechas, _ = wait(pendientes, return_when=FIRST_COMPLETED)
                for futuro in hechas:
                    tarea, numero = pendientes.pop(futuro)
                    resultado = futuro.result()
                    if numero:
                        nombre = "texto" if tarea == "lección" else tarea
                        avisar(f"{nombre.capitalize()} de la lección {numero}")
                    else:
                        avisar("Portada")

                    if tarea == "lección":
                        curso.lecciones.append(resultado)
                        siguiente = numeros.index(numero) + 1
                        if siguiente < len(numeros):
                            lanzar("lección", numeros[siguiente], generar_leccion, foto(),
                                   numeros[siguiente], registro, proveedores.texto)
                        lanzar("test", numero, generar_test, foto(), resultado, registro,
                               proveedores.texto_test)
                        lanzar("voz", numero, generar_voz_leccion, foto(), numero, carpeta,
                               registro, proveedores.voz, HILOS_VOZ)
                        lanzar("imagen", numero, generar_imagen_pieza, f"leccion_{numero}",
                               resultado.descripcion_imagen, carpeta, registro,
                               proveedores.imagen)
                    elif tarea == "test":
                        curso.tests.append(resultado)
                        lanzar("prueba del test", numero, probar_test, foto(), numero,
                               registro, proveedores.revisor)
                    elif tarea == "prueba del test":
                        curso.pruebas_test.append(resultado)
                    elif tarea == "voz":
                        curso.audios.append(resultado)
                        con_voz.add(numero)
                        lanzar_video_si_puede(numero)
                    elif tarea == "imagen":
                        curso.imagenes.append(resultado)
                        if numero:
                            con_imagen.add(numero)
                            lanzar_video_si_puede(numero)
                    elif tarea == "vídeo":
                        curso.videos.append(resultado.relative_to(carpeta).as_posix())
                    guardar_curso(ordenar(curso), carpeta)
        except BaseException:
            # Si algo falla, no merece la pena seguir gastando en lo que quedaba
            for futuro in pendientes:
                futuro.cancel()
            raise

    return ordenar(curso)


def ordenar(curso: Curso) -> Curso:
    """Cada lista en el mismo orden que la generación de una en una."""
    curso.lecciones.sort(key=lambda x: x.numero)
    curso.tests.sort(key=lambda x: x.numero)
    curso.pruebas_test.sort(key=lambda x: x.numero)
    curso.audios.sort(key=lambda x: x.numero)
    curso.imagenes.sort(key=lambda x: (x.pieza != "portada", x.pieza))
    curso.videos.sort()
    return curso
