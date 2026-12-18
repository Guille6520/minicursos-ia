"""Estado de la revisión humana de cada pieza del curso.

Cada pieza está pendiente o aprobada. Lo que importa es qué pasa cuando cambia una
pieza de la que dependen otras: si edito el texto de una lección, su narración ya no
dice lo mismo que el texto y su vídeo tampoco. Esas piezas quedan "desactualizadas" y
no se pueden aprobar hasta regenerarlas. El test de esa lección no hace falta
regenerarlo, pero vuelve a pendiente con un aviso para que alguien lo mire.

Solo se exporta lo aprobado.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from minicursos.esquemas import Curso

ARCHIVO = "revision.json"


class EstadoPieza(BaseModel):
    estado: Literal["pendiente", "aprobada"] = "pendiente"
    # Hay que regenerarla porque cambió algo de lo que sale (no se puede aprobar)
    desactualizada: bool = False
    # Aviso para quien revisa, sin bloquear la aprobación
    aviso: str = ""
    editada_a_mano: bool = False
    regeneraciones: int = 0
    cambiado: str = ""


class Revision(BaseModel):
    piezas: dict[str, EstadoPieza] = {}

    def de(self, pieza: str) -> EstadoPieza:
        return self.piezas.setdefault(pieza, EstadoPieza())


class NoSePuedeAprobar(ValueError):
    pass


def _ahora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def piezas_del_curso(curso: Curso) -> list[str]:
    """Todas las piezas que existen ahora mismo, en el orden en que se revisan."""
    piezas = []
    if curso.temario:
        piezas.append("temario")
    if curso.imagen("portada"):
        piezas.append("portada.imagen")
    for x in curso.lecciones:
        n = x.numero
        piezas.append(f"leccion_{n}.texto")
        if any(t.numero == n for t in curso.tests):
            piezas.append(f"leccion_{n}.test")
        if curso.imagen(f"leccion_{n}"):
            piezas.append(f"leccion_{n}.imagen")
        if any(a.numero == n for a in curso.audios):
            piezas.append(f"leccion_{n}.voz")
        if f"leccion_{n}/video_leccion_{n}.mp4" in curso.videos:
            piezas.append(f"leccion_{n}.video")
    return piezas


def dependencias(pieza: str, curso: Curso) -> tuple[list[str], list[str]]:
    """Qué hay que regenerar y qué conviene revisar cuando cambia una pieza.

    El temario entra en la portada de cada vídeo (título y objetivos de la lección) y
    en su narración, así que si cambia, toda la voz y todos los vídeos se rehacen.
    """
    numeros = [x.numero for x in curso.lecciones]
    if pieza == "temario":
        regenerar = [f"leccion_{n}.{p}" for n in numeros for p in ("voz", "video")]
        return regenerar, []
    if pieza.startswith("leccion_"):
        n, tipo = pieza.removeprefix("leccion_").split(".")
        if tipo == "texto":
            return [f"leccion_{n}.voz", f"leccion_{n}.video"], [f"leccion_{n}.test"]
        if tipo in ("imagen", "voz"):
            return [f"leccion_{n}.video"], []
    return [], []


def cargar_revision(carpeta: Path) -> Revision:
    ruta = carpeta / ARCHIVO
    if not ruta.exists():
        return Revision()
    return Revision.model_validate_json(ruta.read_text(encoding="utf-8"))


def guardar_revision(revision: Revision, carpeta: Path) -> None:
    (carpeta / ARCHIVO).write_text(revision.model_dump_json(indent=2), encoding="utf-8")


def aprobar(revision: Revision, pieza: str) -> None:
    estado = revision.de(pieza)
    if estado.desactualizada:
        raise NoSePuedeAprobar(
            f"{pieza} está desactualizada: regenérala antes de aprobarla"
        )
    estado.estado = "aprobada"
    estado.aviso = ""
    estado.cambiado = _ahora()


def devolver_a_pendiente(revision: Revision, pieza: str) -> None:
    estado = revision.de(pieza)
    estado.estado = "pendiente"
    estado.cambiado = _ahora()


def registrar_cambio(
    revision: Revision, pieza: str, curso: Curso, como: Literal["editada", "regenerada"]
) -> list[str]:
    """Apunta que una pieza ha cambiado y propaga a las que dependen de ella.
    Devuelve las piezas que han quedado desactualizadas."""
    estado = revision.de(pieza)
    estado.estado = "pendiente"
    estado.desactualizada = False
    estado.aviso = ""
    estado.cambiado = _ahora()
    if como == "editada":
        estado.editada_a_mano = True
    else:
        estado.regeneraciones += 1
        # Si se regenera, lo que hubiera editado a mano se ha perdido
        estado.editada_a_mano = False

    regenerar, revisar = dependencias(pieza, curso)
    existentes = set(piezas_del_curso(curso))
    desactualizadas = []
    for otra in regenerar:
        if otra in existentes:
            e = revision.de(otra)
            e.estado = "pendiente"
            e.desactualizada = True
            e.aviso = f"Ha cambiado {pieza}: hay que regenerarla"
            desactualizadas.append(otra)
    for otra in revisar:
        if otra in existentes:
            e = revision.de(otra)
            e.estado = "pendiente"
            e.aviso = f"Ha cambiado {pieza}: comprueba que sigue cuadrando"
    return desactualizadas


def resumen(revision: Revision, curso: Curso) -> dict[str, int]:
    piezas = piezas_del_curso(curso)
    estados = [revision.de(p) for p in piezas]
    return {
        "total": len(piezas),
        "aprobadas": sum(e.estado == "aprobada" for e in estados),
        "desactualizadas": sum(e.desactualizada for e in estados),
    }


def aprobadas(revision: Revision, curso: Curso) -> list[str]:
    return [p for p in piezas_del_curso(curso) if revision.de(p).estado == "aprobada"]
