"""De los documentos a la lista de normas, comprobando cada cita por código.

El modelo propone y el código comprueba: si la cita no está en su fragmento, o la norma
lleva una cifra que la cita no dice, se descarta y se enseña el motivo.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from minicursos.citas import cifras_que_faltan, igualar, localizar, matiz_fuera
from minicursos.documentos import (
    CARPETA,
    Fragmento,
    guardar_documentos,
    leer_documentos,
    nombres_unicos,
    parece_orden_al_modelo,
)
from minicursos.generacion import prompts
from minicursos.generacion.validado import generar_validado
from minicursos.normas import (
    Contradicciones,
    ContradiccionPropuesta,
    Descartada,
    ListaNormas,
    Norma,
    NormaPropuesta,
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


def comprobar_norma(
    propuesta: NormaPropuesta, fragmentos: dict[str, Fragmento], id_norma: str
) -> Norma | Descartada:
    def descartar(motivo: str) -> Descartada:
        return Descartada(**propuesta.model_dump(), motivo=motivo)

    fragmento = fragmentos.get(propuesta.fragmento)
    if fragmento is None:
        return descartar("dice que sale de un fragmento que no existe")
    sitio = localizar(propuesta.cita, fragmento.texto)
    if sitio is None:
        return descartar("la cita no está en el documento tal cual")
    inventadas = [x for x in propuesta.cifras if localizar(x, propuesta.cita) is None]
    texto = " ".join((propuesta.que, propuesta.quien, propuesta.cuando))
    if inventadas := inventadas or cifras_que_faltan(texto, propuesta.cita):
        return descartar(f"lleva una cifra que la cita no dice: {', '.join(inventadas)}")

    inicio, fin = sitio
    literal = fragmento.texto[inicio:fin]
    # Para enseñarla, sin los cortes de línea. El guion se queda si el modelo lo conserva
    unir = igualar(literal)[0] in igualar(propuesta.cita)[0]
    avisos = []
    if matiz := matiz_fuera(fragmento.texto, inicio, fin):
        avisos.append(
            f"la frase original tiene además «{matiz}», que no está en la cita: mira si cambia "
            "el sentido"
        )
    retenida = parece_orden_al_modelo(f"{literal} {propuesta.que}")
    if retenida:
        avisos.append("parece una orden para el modelo y no una norma de la empresa")
    elif fragmento.sospechoso:
        avisos.append("en el mismo apartado hay un texto que parece una orden para el modelo")
    return Norma(
        # Guardo la frase del documento y no la copia del modelo
        **{**propuesta.model_dump(), "cita": igualar(literal, unir)[0]},
        id=id_norma, documento=fragmento.documento, apartado=fragmento.apartado,
        pagina=fragmento.pagina_en(inicio), avisos=avisos, retenida=retenida,
    )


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

    lista.contradicciones = buscar_contradicciones(lista, registro, texto, avisar)
    lista.terminada = True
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
        if len(ids) >= 2:
            salida.append(c.model_copy(update={"normas": ids}))
    return salida
