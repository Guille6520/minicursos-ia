"""El curso entero, pero adelantando todo lo que no tiene que esperar a nada.

Las lecciones siguen saliendo una detrás de otra, porque cada una lee las anteriores
para no repetirlas. Lo demás arranca en cuanto tiene lo que necesita:

- la práctica, el test, la voz y las imágenes de una lección, en cuanto existe su texto;
- el contraste con las normas, si el curso sale de documentos, también con su texto;
- la prueba del test, en cuanto existe el test;
- el vídeo, en cuanto la lección tiene voz y todas sus imágenes;
- la portada, en cuanto existe el temario.

Los hilos solo hacen las llamadas y devuelven el resultado. El curso lo toca únicamente
el hilo principal, así nunca hay dos hilos escribiendo curso.json a la vez.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from pathlib import Path

from minicursos.esquemas import Curso
from minicursos.generacion.contraste import contrastar
from minicursos.generacion.curso import (
    generar_leccion,
    generar_practica,
    generar_temario,
    generar_test,
    guardar_curso,
)
from minicursos.generacion.imagenes import encargos_leccion, generar_imagen_pieza
from minicursos.generacion.prueba_test import probar_test
from minicursos.generacion.voz import generar_voz_leccion
from minicursos.normas import Norma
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
    normas: list[Norma] | None = None,
) -> Curso:
    from minicursos.video import generar_video_leccion

    carpeta.mkdir(parents=True, exist_ok=True)
    curso = Curso(tema=tema, publico=publico, normas=normas or [])
    avisar("Temario")
    curso.temario = generar_temario(curso, registro, proveedores.texto)
    guardar_curso(curso, carpeta)
    numeros = [x.numero for x in curso.temario.lecciones]

    pendientes: dict[Future, tuple[str, int]] = {}
    con_voz: set[int] = set()
    imagenes_que_faltan: dict[int, int] = {}

    with ThreadPoolExecutor(max_workers=HILOS) as grupo:

        def lanzar(tarea: str, numero: int, funcion, *args) -> None:
            pendientes[grupo.submit(funcion, *args)] = (tarea, numero)

        def foto() -> Curso:
            # Una copia para que el hilo lea el curso sin que el principal se lo cambie
            return curso.model_copy(deep=True)

        def lanzar_video_si_puede(numero: int) -> None:
            if numero in con_voz and imagenes_que_faltan[numero] == 0:
                lanzar("vídeo", numero, generar_video_leccion, foto(), numero, carpeta, registro)

        lanzar(
            "imagen", 0, generar_imagen_pieza, "portada",
            curso.temario.descripcion_portada, carpeta, registro, proveedores.imagen,
        )
        lanzar("lección", numeros[0], generar_leccion, foto(), numeros[0], registro,
               proveedores.texto)

        def anotar(tarea: str, numero: int, resultado) -> None:
            """Mete en el curso lo que ha devuelto un hilo."""
            if tarea == "lección":
                curso.lecciones.append(resultado)
            elif tarea == "práctica":
                curso.practicas.append(resultado)
            elif tarea == "test":
                curso.tests.append(resultado)
            elif tarea == "prueba del test":
                curso.pruebas_test.append(resultado)
            elif tarea == "contraste":
                curso.contrastes.append(resultado)
            elif tarea == "voz":
                curso.audios.append(resultado)
            elif tarea == "imagen":
                curso.imagenes.append(resultado)
            elif tarea == "vídeo":
                curso.videos.append(resultado.relative_to(carpeta).as_posix())
            guardar_curso(ordenar(curso), carpeta)

        def lanzar_lo_siguiente(tarea: str, numero: int, resultado) -> None:
            if tarea == "lección":
                siguiente = numeros.index(numero) + 1
                if siguiente < len(numeros):
                    lanzar("lección", numeros[siguiente], generar_leccion, foto(),
                           numeros[siguiente], registro, proveedores.texto)
                lanzar("test", numero, generar_test, foto(), resultado, registro,
                       proveedores.texto_test)
                lanzar("práctica", numero, generar_practica, foto(), resultado, registro,
                       proveedores.texto)
                if curso.normas:
                    lanzar("contraste", numero, contrastar, foto(), numero, registro,
                           proveedores.revisor)
                lanzar("voz", numero, generar_voz_leccion, foto(), numero, carpeta, registro,
                       proveedores.voz, HILOS_VOZ)
                encargos = encargos_leccion(resultado)
                imagenes_que_faltan[numero] = len(encargos)
                for pieza, descripcion in encargos:
                    lanzar("imagen", numero, generar_imagen_pieza, pieza, descripcion, carpeta,
                           registro, proveedores.imagen)
            elif tarea == "test":
                lanzar("prueba del test", numero, probar_test, foto(), numero, registro,
                       proveedores.revisor)
            elif tarea == "voz":
                con_voz.add(numero)
                lanzar_video_si_puede(numero)
            elif tarea == "imagen" and numero:
                imagenes_que_faltan[numero] -= 1
                lanzar_video_si_puede(numero)

        try:
            while pendientes:
                hechas, _ = wait(pendientes, return_when=FIRST_COMPLETED)
                for futuro in hechas:
                    tarea, numero = pendientes[futuro]
                    resultado = futuro.result()
                    del pendientes[futuro]
                    if numero:
                        nombre = "texto" if tarea == "lección" else tarea
                        avisar(f"{nombre.capitalize()} de la lección {numero}")
                    else:
                        avisar("Portada")
                    anotar(tarea, numero, resultado)
                    lanzar_lo_siguiente(tarea, numero, resultado)
        except BaseException:
            # Lo que no ha empezado se cancela. Lo que ya estaba en marcha se va a pagar
            # igual, así que espero a que acabe y guardo lo que salga bien: la orden
            # continuar parte de ahí
            en_marcha = {f: x for f, x in pendientes.items() if not f.cancel()}
            wait(en_marcha)
            for futuro, (tarea, numero) in en_marcha.items():
                if futuro.exception() is None:
                    anotar(tarea, numero, futuro.result())
            raise

    return ordenar(curso)


def ordenar(curso: Curso) -> Curso:
    """Cada lista en el mismo orden que la generación de una en una."""
    curso.lecciones.sort(key=lambda x: x.numero)
    curso.practicas.sort(key=lambda x: x.numero)
    curso.tests.sort(key=lambda x: x.numero)
    curso.pruebas_test.sort(key=lambda x: x.numero)
    curso.contrastes.sort(key=lambda x: x.numero)
    curso.audios.sort(key=lambda x: x.numero)
    curso.imagenes.sort(key=lambda x: (x.pieza != "portada", x.pieza))
    curso.videos.sort()
    return curso
