"""Comprobar una norma contra su documento y cambiar la lista a mano.

Lo que corrige una persona pasa por la misma comprobación que lo que propone el modelo, con
una diferencia: si la norma lleva una cifra que la cita no dice, a la persona se le avisa en
vez de descartársela. Puede saber algo que el documento no cuenta.
"""

from __future__ import annotations

from minicursos.citas import cifras_que_faltan, igualar, localizar, matiz_fuera
from minicursos.documentos import Fragmento, parece_orden_al_modelo
from minicursos.normas import Descartada, ListaNormas, Norma, NormaPropuesta

SIN_CITA = "la ha escrito quien revisa y no tiene cita en los documentos"

# Cuánto se enseña alrededor de una cita, a cada lado
CONTEXTO = 400


class CitaNoEncontrada(ValueError):
    pass


def _norma(datos: dict, id_norma: str, fragmento: Fragmento, sitio: tuple[int, int]) -> Norma:
    inicio, fin = sitio
    literal = fragmento.texto[inicio:fin]
    # Para enseñarla, sin los cortes de línea. El guion se queda si quien la copió lo conserva
    unir = igualar(literal)[0] in igualar(datos["cita"])[0]
    avisos = []
    if matiz := matiz_fuera(fragmento.texto, inicio, fin):
        avisos.append(
            f"la frase original tiene además «{matiz}», que no está en la cita: mira si cambia "
            "el sentido"
        )
    retenida = parece_orden_al_modelo(f"{literal} {datos['que']}")
    if retenida:
        avisos.append("parece una orden para el modelo y no una norma de la empresa")
    elif fragmento.sospechoso:
        avisos.append("en el mismo apartado hay un texto que parece una orden para el modelo")
    return Norma(
        # Guardo la frase del documento y no la copia
        **{**datos, "cita": igualar(literal, unir)[0], "fragmento": fragmento.id},
        id=id_norma, documento=fragmento.documento, apartado=fragmento.apartado,
        pagina=fragmento.pagina_en(inicio), avisos=avisos, retenida=retenida,
    )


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
    # "En el puesto 2, nunca en el 5": el modelo apunta "puesto 5", que no está tal cual pero
    # tampoco es inventado. Con que esté cada palabra me vale
    inventadas = [
        x for x in propuesta.cifras
        if any(localizar(palabra, propuesta.cita) is None for palabra in x.split())
    ]
    texto = " ".join((propuesta.que, propuesta.quien, propuesta.cuando))
    if inventadas := inventadas or cifras_que_faltan(texto, propuesta.cita):
        return descartar(f"lleva una cifra que la cita no dice: {', '.join(inventadas)}")
    datos = propuesta.model_dump()
    datos["cifras"] = [x for x in propuesta.cifras if localizar(x, propuesta.cita)]
    return _norma(datos, id_norma, fragmento, sitio)


def norma_a_mano(
    id_norma: str, que: str, quien: str, cuando: str, cita: str,
    fragmentos: list[Fragmento], anterior: Norma | None = None,
) -> Norma:
    """Una norma corregida o añadida por una persona. Sin cita vale, pero queda marcada."""
    datos = {"que": que.strip(), "quien": quien.strip(), "cuando": cuando.strip()}
    cita = cita.strip()
    if not cita:
        return Norma(**datos, id=id_norma, a_mano=True, avisos=[SIN_CITA])
    # Primero en su fragmento de siempre: la misma frase puede estar en dos sitios
    suyo = anterior.fragmento if anterior else ""
    for f in sorted(fragmentos, key=lambda f: f.id != suyo):
        if sitio := localizar(cita, f.texto):
            norma = _norma({**datos, "cita": cita}, id_norma, f, sitio)
            break
    else:
        # Un curso puede haberse separado de su lista de normas. Si la cita no se ha tocado,
        # sigue valiendo
        if anterior is None or cita != anterior.cita:
            raise CitaNoEncontrada(
                "Esa cita no está en los documentos tal cual. Cópiala del documento o déjala "
                "vacía."
            )
        norma = Norma.model_validate({**anterior.model_dump(), **datos})
    norma.a_mano = True
    if anterior:
        norma.cifras = [x for x in anterior.cifras if localizar(x, norma.cita)]
    if sobran := cifras_que_faltan(" ".join(datos.values()), norma.cita):
        norma.avisos.append(f"dice {', '.join(sobran)} y su cita no")
    return norma


def _sin_contradicciones_de(lista: ListaNormas, id_norma: str) -> None:
    for c in lista.contradicciones:
        c.normas = [x for x in c.normas if x != id_norma]
    lista.contradicciones = [c for c in lista.contradicciones if len(c.normas) > 1]


def _nuevo_id(lista: ListaNormas) -> str:
    # Contando las quitadas: un identificador no se vuelve a usar para otra cosa
    return f"N{max([0, *(int(n.id[1:]) for n in lista.normas + lista.quitadas)]) + 1}"


def anadir(
    lista: ListaNormas, que: str, quien: str = "", cuando: str = "", cita: str = ""
) -> Norma:
    norma = norma_a_mano(_nuevo_id(lista), que, quien, cuando, cita, lista.fragmentos)
    lista.normas.append(norma)
    lista.sin_comparar = True
    return norma


def corregir(
    lista: ListaNormas, id_norma: str, que: str, quien: str, cuando: str, cita: str
) -> Norma:
    anterior = lista.norma(id_norma)
    norma = norma_a_mano(id_norma, que, quien, cuando, cita, lista.fragmentos, anterior)
    lista.normas[lista.normas.index(anterior)] = norma
    lista.sin_comparar = True
    return norma


def quitar(lista: ListaNormas, id_norma: str) -> None:
    norma = lista.norma(id_norma)
    lista.normas.remove(norma)
    lista.quitadas.append(norma)
    _sin_contradicciones_de(lista, id_norma)


def recuperar(lista: ListaNormas, id_norma: str) -> None:
    norma = next(n for n in lista.quitadas if n.id == id_norma)
    lista.quitadas.remove(norma)
    lista.normas = sorted([*lista.normas, norma], key=lambda n: int(n.id[1:]))
    # Pudo quitarse por chocar con otra que sigue ahí
    lista.sin_comparar = True


def aceptar(lista: ListaNormas, id_norma: str) -> None:
    """Una persona ha leído la norma que parecía una orden y dice que es una norma."""
    lista.norma(id_norma).retenida = False
    lista.sin_comparar = True


def decidir(lista: ListaNormas, contradiccion: int, vale: str | None) -> None:
    """De las que chocan se queda una; con None valen todas, porque no se contradecían."""
    ids = list(lista.contradicciones[contradiccion].normas)
    if vale is None:
        lista.compatibles.append(sorted(ids))
        del lista.contradicciones[contradiccion]
        return
    for otra in ids:
        if otra != vale:
            quitar(lista, otra)


def en_su_sitio(norma: Norma, fragmentos: list[Fragmento]) -> tuple[str, str, str] | None:
    """La cita dentro del párrafo original: lo de antes, la cita y lo de después."""
    fragmento = next((f for f in fragmentos if f.id == norma.fragmento), None)
    if fragmento is None or not norma.cita:
        return None
    sitio = localizar(norma.cita, fragmento.texto)
    if sitio is None:
        return None
    inicio, fin = sitio
    antes, despues = fragmento.texto[:inicio], fragmento.texto[fin:]
    antes = antes.rpartition("\n\n")[2]
    despues = despues.partition("\n\n")[0]
    if len(antes) > CONTEXTO:
        antes = "…" + antes[-CONTEXTO:]
    if len(despues) > CONTEXTO:
        despues = despues[:CONTEXTO] + "…"
    return antes, fragmento.texto[inicio:fin], despues
