"""De los documentos a la lista de normas, comprobando cada cita por código
(edicion_normas.py).

El modelo propone y el código comprueba: si la cita no está en su fragmento, o la norma
lleva una cifra que la cita no dice, se descarta y se enseña el motivo.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from minicursos.citas import igualar
from minicursos.documentos import (
    CARPETA,
    Fragmento,
    guardar_documentos,
    leer_documentos,
    nombres_unicos,
)
from minicursos.edicion_normas import comprobar_norma
from minicursos.generacion import prompts
from minicursos.generacion.validado import generar_validado
from minicursos.normas import (
    Contradicciones,
    ContradiccionPropuesta,
    Descartada,
    ListaNormas,
    Norma,
    TandaNormas,
    cargar_normas,
    guardar_normas,
    ruta_normas,
)
from minicursos.proveedores.base import ProveedorTexto
from minicursos.registro import ARCHIVO as LLAMADAS
from minicursos.registro import Registro

# Con tandas más grandes el modelo se salta normas; con más pequeñas se pagan más veces
# las instrucciones. Es un punto de partida, sin medir todavía
CARACTERES_POR_TANDA = 20_000


class CarpetaOcupada(FileExistsError):
    pass


def _tandas(fragmentos: list[Fragmento]) -> list[list[Fragmento]]:
    tandas: list[list[Fragmento]] = []
    largo = 0
    for f in fragmentos:
        if not tandas or largo + len(f.texto) > CARACTERES_POR_TANDA:
            tandas.append([])
            largo = 0
        tandas[-1].append(f)
        largo += len(f.texto)
    return tandas


def _huella(tema: str, publico: str, fragmentos: list[Fragmento]) -> str:
    h = hashlib.sha256(f"{tema}\0{publico}".encode())
    for f in fragmentos:
        h.update(f"\0{f.documento}\0{f.texto}".encode())
    return h.hexdigest()[:16]


def preparar_lista(
    tema: str,
    publico: str,
    archivos: list[tuple[str, bytes]],
    carpeta: Path,
    rehacer: bool = False,
) -> ListaNormas:
    """Lee los documentos y los copia junto al curso. Si ya había una lista de los mismos
    documentos, la devuelve como esté: puede llevar trabajo pagado o corregido a mano."""
    nombres = nombres_unicos([nombre for nombre, _ in archivos])
    archivos = list(zip(nombres, (datos for _, datos in archivos), strict=True))
    lectura = leer_documentos(archivos)
    huella = _huella(tema, publico, lectura.fragmentos)

    if (carpeta / "curso.json").exists():
        raise CarpetaOcupada(f"En {carpeta} ya hay un curso. Elige otra con --carpeta.")
    if ruta_normas(carpeta).exists() and not rehacer:
        lista = cargar_normas(carpeta)
        if lista.huella != huella:
            raise CarpetaOcupada(
                f"En {carpeta} hay una lista de normas de otros documentos, otro tema u otro "
                "público. Elige otra carpeta con --carpeta o, si quieres perderla, añade --rehacer."
            )
        return lista

    if rehacer:
        (carpeta / LLAMADAS).unlink(missing_ok=True)
        # Solo los documentos de la lista anterior, por si alguien ha dejado algo más ahí
        if ruta_normas(carpeta).exists():
            for nombre in {f.documento for f in cargar_normas(carpeta).fragmentos}:
                (carpeta / CARPETA / nombre).unlink(missing_ok=True)
    guardar_documentos(archivos, carpeta)
    lista = ListaNormas(
        tema=tema, publico=publico, huella=huella, avisos=lectura.avisos,
        fragmentos=lectura.fragmentos,
    )
    guardar_normas(lista, carpeta)
    return lista


def _repetida(norma: Norma, lista: ListaNormas) -> bool:
    return any(
        n.fragmento == norma.fragmento and n.que == norma.que
        and igualar(n.cita)[0] == igualar(norma.cita)[0]
        for n in lista.normas
    )


def extraer_normas(
    lista: ListaNormas,
    carpeta: Path,
    registro: Registro,
    texto: ProveedorTexto,
    avisar: Callable[[str], None] = lambda _: None,
) -> ListaNormas:
    """Recorre todos los fragmentos y después busca contradicciones. Guarda tras cada tanda."""
    if lista.terminada:
        return lista
    pendientes = [f for f in lista.fragmentos if f.id not in lista.leidos]
    tandas = _tandas(pendientes)
    for i, tanda in enumerate(tandas, 1):
        avisar(f"Leyendo los documentos, tanda {i} de {len(tandas)}")
        respuesta = generar_validado(
            registro, f"normas.{tanda[0].id}", texto, TandaNormas, prompts.SISTEMA_NORMAS,
            prompts.extraer_normas(lista.tema, lista.publico, tanda),
        )
        # Solo valen los fragmentos que ha visto en esta tanda
        vistos = {f.id: f for f in tanda}
        for propuesta in respuesta.normas:
            r = comprobar_norma(propuesta, vistos, f"N{len(lista.normas) + 1}")
            if isinstance(r, Descartada):
                lista.descartadas.append(r)
            elif not _repetida(r, lista):
                lista.normas.append(r)
        lista.leidos += [f.id for f in tanda]
        guardar_normas(lista, carpeta)

    return comparar_normas(lista, carpeta, registro, texto, avisar)


def comparar_normas(
    lista: ListaNormas,
    carpeta: Path,
    registro: Registro,
    texto: ProveedorTexto,
    avisar: Callable[[str], None] = lambda _: None,
) -> ListaNormas:
    """Busca contradicciones en la lista tal como está ahora."""
    lista.contradicciones = buscar_contradicciones(lista, registro, texto, avisar)
    lista.terminada, lista.sin_comparar = True, False
    guardar_normas(lista, carpeta)
    return lista


def buscar_contradicciones(
    lista: ListaNormas,
    registro: Registro,
    texto: ProveedorTexto,
    avisar: Callable[[str], None] = lambda _: None,
) -> list[ContradiccionPropuesta]:
    """Una sola llamada con todas las normas: por tandas, nadie vería a la vez las dos que
    chocan. Las retenidas no van, porque su texto iría dirigido a este mismo modelo."""
    normas = [n for n in lista.normas if not n.retenida]
    if len(normas) < 2:
        return []
    avisar("Buscando normas que se contradigan")
    respuesta = generar_validado(
        registro, "normas.contradicciones", texto, Contradicciones, prompts.SISTEMA_NORMAS,
        prompts.contradicciones(normas),
    )
    conocidas = {n.id for n in normas}
    salida = []
    for c in respuesta.contradicciones:
        ids = [x for x in dict.fromkeys(c.normas) if x in conocidas]
        # Si una persona ya ha dicho que valen todas, no se le pregunta otra vez
        if len(ids) >= 2 and not any(set(ids) <= set(x) for x in lista.compatibles):
            salida.append(c.model_copy(update={"normas": ids}))
    return salida
