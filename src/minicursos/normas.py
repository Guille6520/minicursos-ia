"""La lista de normas de una empresa: lo que sale de sus documentos y lo que irá al curso.

Se guarda en documentos/normas.json, dentro de la carpeta del curso, y al lado va
normas.md, que es la misma lista para leerla de un vistazo.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from minicursos.archivos import escribir_atomico
from minicursos.documentos import CARPETA, Fragmento

ARCHIVO = "normas.json"


# --- Lo que devuelve el modelo


class NormaPropuesta(BaseModel):
    que: str = Field(min_length=5, max_length=300, description="La norma, en una frase clara")
    quien: str = Field(
        default="", max_length=120, description="A quién obliga; vacío si no lo dice"
    )
    cuando: str = Field(
        default="", max_length=160, description="En qué momento o situación; vacío si no lo dice"
    )
    cifras: list[str] = Field(
        default=[], description='Cifras con su unidad, copiadas de la cita: "2 metros"'
    )
    cita: str = Field(
        min_length=8, max_length=800,
        description="Frase o frases completas del fragmento, copiadas letra por letra",
    )
    fragmento: str = Field(description="Identificador del fragmento de donde sale la cita")


class TandaNormas(BaseModel):
    normas: list[NormaPropuesta] = Field(description="Vacía si los fragmentos no traen normas")


class ContradiccionPropuesta(BaseModel):
    normas: list[str] = Field(min_length=2, description="Identificadores de las que chocan")
    motivo: str = Field(min_length=5, max_length=300, description="En qué se contradicen")


class Contradicciones(BaseModel):
    contradicciones: list[ContradiccionPropuesta] = Field(description="Vacía si no hay ninguna")


# --- Lo que se guarda


class Norma(NormaPropuesta):
    # Quien revisa puede añadir una norma que no está escrita en ningún documento
    cita: str = ""
    fragmento: str = ""
    id: str
    documento: str = ""
    apartado: str = ""
    pagina: int | None = None
    avisos: list[str] = []
    # Una cita que parece una orden para el modelo no entra hasta que la acepta una persona
    retenida: bool = False
    a_mano: bool = False

    @property
    def origen(self) -> str:
        if not self.documento:
            return "Añadida en la revisión, sin cita en los documentos"
        partes = [self.documento]
        if self.pagina is not None:
            partes.append(f"página {self.pagina}")
        if self.apartado:
            partes.append(self.apartado)
        return ", ".join(partes)


class Descartada(NormaPropuesta):
    motivo: str


class ListaNormas(BaseModel):
    tema: str
    publico: str
    huella: str = Field(description="De los documentos, el tema y el público")
    avisos: list[str] = []
    fragmentos: list[Fragmento] = []
    # Fragmentos ya leídos por el modelo: si se corta a medias, sigue por el siguiente
    leidos: list[str] = []
    normas: list[Norma] = []
    descartadas: list[Descartada] = []
    contradicciones: list[ContradiccionPropuesta] = []
    # Lo que ha decidido una persona
    quitadas: list[Norma] = []
    compatibles: list[list[str]] = []
    # Ha cambiado alguna norma desde la última vez que se buscaron contradicciones
    sin_comparar: bool = False
    terminada: bool = False

    def norma(self, id_norma: str) -> Norma | None:
        return next((n for n in self.normas if n.id == id_norma), None)

    @property
    def en_conflicto(self) -> set[str]:
        return {n for c in self.contradicciones for n in c.normas}

    @property
    def utilizables(self) -> list[Norma]:
        """Las que pueden ir al curso sin que nadie decida nada más."""
        return [n for n in self.normas if n.id not in self.en_conflicto and not n.retenida]


def ruta_normas(carpeta: Path) -> Path:
    return carpeta / CARPETA / ARCHIVO


def guardar_normas(lista: ListaNormas, carpeta: Path) -> Path:
    ruta = ruta_normas(carpeta)
    escribir_atomico(ruta.with_suffix(".md"), en_markdown(lista))
    return escribir_atomico(ruta, lista.model_dump_json(indent=2))


def cargar_normas(carpeta: Path) -> ListaNormas:
    return ListaNormas.model_validate_json(ruta_normas(carpeta).read_text(encoding="utf-8"))


def _una_linea(texto: str) -> str:
    return " ".join(texto.split())


def en_markdown(lista: ListaNormas) -> str:
    fuera = len(lista.normas) - len(lista.utilizables)
    lineas = [
        f"# Normas para «{_una_linea(lista.tema)}»", "",
        f"{len(lista.normas)} normas encontradas: {len(lista.utilizables)} listas para el curso, "
        f"{fuera} a la espera de que alguien decida y {len(lista.descartadas)} descartadas.", "",
        "La lista que vale es la de la app: esta es una copia para leerla.", "",
    ]
    if not lista.terminada:
        lineas += ["**La lista está a medias: faltan documentos por leer o comparar.**", ""]
    if lista.avisos:
        lineas += ["## Avisos de lectura", ""] + [f"- {a}" for a in lista.avisos] + [""]
    if lista.contradicciones:
        lineas += ["## Se contradicen", ""]
        for c in lista.contradicciones:
            lineas.append(f"- **{' y '.join(c.normas)}**: {_una_linea(c.motivo)}")
            for n in filter(None, map(lista.norma, c.normas)):
                lineas.append(f"  - {n.id}: «{_una_linea(n.cita)}» ({n.origen})")
        lineas.append("")
    lineas += ["## Normas", ""]
    for n in lista.normas:
        estado = ""
        if n.id in lista.en_conflicto:
            estado = " (en espera: se contradice con otra)"
        elif n.retenida:
            estado = " (en espera: parece una orden para el modelo)"
        lineas.append(f"### {n.id}. {_una_linea(n.que)}{estado}")
        lineas.append("")
        for nombre, valor in (
            ("Quién", n.quien), ("Cuándo", n.cuando), ("Cifras", ", ".join(n.cifras))
        ):
            if valor:
                lineas.append(f"- {nombre}: {_una_linea(valor)}")
        if n.cita:
            lineas.append(f"- Cita: «{_una_linea(n.cita)}»")
        lineas.append(f"- De: {n.origen}")
        lineas += [f"- Aviso: {a}" for a in n.avisos] + [""]
    if lista.descartadas:
        lineas += ["## Descartadas", ""]
        for d in lista.descartadas:
            lineas.append(
                f"- {_una_linea(d.que)} Cita propuesta: «{_una_linea(d.cita)}». Motivo: {d.motivo}"
            )
        lineas.append("")
    return "\n".join(lineas)
