"""Punto de arranque de una generación completa. Lo usan la línea de comandos y la app, para
que las dos generen, midan y guarden exactamente igual."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from minicursos.config import Ajustes
from minicursos.esquemas import Curso
from minicursos.generacion.completo import continuar_curso, generar_curso_completo
from minicursos.generacion.normas import comparar_normas, extraer_normas, preparar_lista
from minicursos.generacion.paralelo import generar_curso_paralelo
from minicursos.normas import ListaNormas, cargar_normas, ruta_normas
from minicursos.precios import TablaPrecios
from minicursos.proveedores.fabrica import crear_proveedores
from minicursos.registro import Registro, guardar_informe
from minicursos.revision import ARCHIVO as REVISION
from minicursos.revision import cargar_revision


class CursoConRevision(FileExistsError):
    pass


class SinNormas(ValueError):
    pass


def preparar_carpeta(carpeta: Path, rehacer: bool = False) -> None:
    """Deja la carpeta lista para un curso nuevo. Si dentro hay piezas aprobadas no la toco
    sin permiso: es trabajo de una persona, no algo que se regenere."""
    if not rehacer and any(
        e.estado == "aprobada" for e in cargar_revision(carpeta).piezas.values()
    ):
        raise CursoConRevision(
            f"En {carpeta} hay un curso con piezas aprobadas. Usa otra carpeta o, si de verdad "
            "quieres perder esa revisión, añade --rehacer."
        )
    if not rehacer and ruta_normas(carpeta).exists():
        raise CursoConRevision(
            f"En {carpeta} hay una lista de normas. Para generar su curso usa la orden "
            "continuar; para otro distinto, elige otra carpeta."
        )
    carpeta.mkdir(parents=True, exist_ok=True)
    for archivo in ("llamadas.jsonl", REVISION):
        (carpeta / archivo).unlink(missing_ok=True)


def generar_todo(
    tema: str,
    publico: str,
    carpeta: Path,
    ajustes: Ajustes,
    datos_precios: dict,
    simulado: bool = False,
    en_serie: bool = False,
    rehacer: bool = False,
    avisar: Callable[[str], None] = print,
) -> tuple[Curso, float]:
    """Genera el curso entero y devuelve también los segundos de reloj."""
    preparar_carpeta(carpeta, rehacer)
    registro = Registro(
        carpeta, TablaPrecios(datos_precios), ajustes.secretos(), ajustes.tope_gasto_eur
    )
    generar = generar_curso_completo if en_serie else generar_curso_paralelo
    inicio = time.perf_counter()
    try:
        with registro.seguir("generar curso"):
            curso = generar(
                tema, publico, carpeta, registro, crear_proveedores(ajustes, simulado), avisar
            )
    except BaseException:
        # Aunque falle, lo gastado hasta aquí tiene que verse
        guardar_informe(registro, datos_precios)
        raise
    reloj = time.perf_counter() - inicio
    guardar_informe(registro, datos_precios, tiempo_reloj_s=reloj)
    return curso, reloj


def _con_registro(
    carpeta: Path, ajustes: Ajustes, datos_precios: dict, nombre: str,
    hacer: Callable[[Registro], ListaNormas],
) -> ListaNormas:
    registro = Registro(
        carpeta, TablaPrecios(datos_precios), ajustes.secretos(), ajustes.tope_gasto_eur
    )
    try:
        with registro.seguir(nombre):
            return hacer(registro)
    finally:
        guardar_informe(registro, datos_precios)


def sacar_normas(
    tema: str,
    publico: str,
    archivos: list[tuple[str, bytes]],
    carpeta: Path,
    ajustes: Ajustes,
    datos_precios: dict,
    simulado: bool = False,
    rehacer: bool = False,
    avisar: Callable[[str], None] = print,
) -> ListaNormas:
    """Primera mitad de un curso con documentos. La segunda es continuar()."""
    lista = preparar_lista(tema, publico, archivos, carpeta, rehacer)
    if not simulado and not lista.terminada:
        avisar("Mando el texto de los documentos a la API de Anthropic")
    return seguir_con_normas(carpeta, ajustes, datos_precios, simulado, avisar)


def seguir_con_normas(
    carpeta: Path,
    ajustes: Ajustes,
    datos_precios: dict,
    simulado: bool = False,
    avisar: Callable[[str], None] = print,
) -> ListaNormas:
    """Acaba una lista a medias o, si ya estaba acabada y la han corregido, la vuelve a
    comparar. Si no hay nada que hacer, no llama a nadie."""
    lista = cargar_normas(carpeta)

    def hacer(registro: Registro) -> ListaNormas:
        texto = crear_proveedores(ajustes, simulado).texto
        funcion = comparar_normas if lista.terminada and lista.sin_comparar else extraer_normas
        return funcion(lista, carpeta, registro, texto, avisar)

    return _con_registro(carpeta, ajustes, datos_precios, "sacar normas", hacer)


def _empezar_desde_normas(
    carpeta: Path, registro: Registro, ajustes: Ajustes, simulado: bool,
    avisar: Callable[[str], None],
) -> Curso:
    lista = cargar_normas(carpeta)
    if not lista.terminada:
        raise SinNormas("La lista de normas está a medias. Repite la orden normas para acabarla.")
    if not lista.utilizables:
        raise SinNormas("Ninguna norma puede ir al curso: están en espera o no se encontró nada.")
    if fuera := len(lista.normas) - len(lista.utilizables):
        avisar(f"{fuera} normas en espera se quedan fuera del curso")
    return generar_curso_paralelo(
        lista.tema, lista.publico, carpeta, registro, crear_proveedores(ajustes, simulado),
        avisar, lista.utilizables,
    )


def continuar(
    carpeta: Path,
    ajustes: Ajustes,
    datos_precios: dict,
    simulado: bool = False,
    avisar: Callable[[str], None] = print,
) -> Curso:
    """Termina un curso a medias o, si solo hay una lista de normas, lo genera con ellas."""
    registro = Registro(
        carpeta, TablaPrecios(datos_precios), ajustes.secretos(), ajustes.tope_gasto_eur
    )
    try:
        if not (carpeta / "curso.json").exists() and ruta_normas(carpeta).exists():
            with registro.seguir("generar curso"):
                return _empezar_desde_normas(carpeta, registro, ajustes, simulado, avisar)
        with registro.seguir("continuar curso"):
            return continuar_curso(
                carpeta, registro, crear_proveedores(ajustes, simulado), avisar
            )
    finally:
        guardar_informe(registro, datos_precios)
