"""Estado de la revisión humana de cada pieza del curso.

Cada pieza está pendiente o aprobada. Lo que importa es qué pasa cuando cambia una
pieza de la que dependen otras: si edito el texto de una lección, su narración ya no
dice lo mismo que el texto y su vídeo tampoco. Esas piezas quedan "desactualizadas" y
no se pueden aprobar hasta regenerarlas. El test de esa lección no hace falta
regenerarlo, pero vuelve a pendiente con un aviso para que alguien lo mire.

Una aprobación vale para el contenido que se aprobó, no para el nombre de la pieza. Al
aprobar se guarda una huella y al exportar se comprueba: si alguien regenera el curso en la
misma carpeta o toca curso.json a mano, la aprobación deja de contar.

Solo se exporta lo aprobado.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from minicursos.archivos import dentro_del_curso, escribir_atomico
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
    # Huella de lo que se aprobó
    huella: str = ""


class Sesion(BaseModel):
    """Un rato de revisión, de que se pulsa Empezar a que se pulsa Terminar."""

    inicio: datetime
    fin: datetime | None = None

    @property
    def minutos(self) -> float:
        return ((self.fin or datetime.now(UTC)) - self.inicio).total_seconds() / 60


class Revision(BaseModel):
    piezas: dict[str, EstadoPieza] = {}
    sesiones: list[Sesion] = []

    @property
    def sesion_abierta(self) -> Sesion | None:
        return next((s for s in self.sesiones if s.fin is None), None)

    @property
    def minutos(self) -> float:
        return sum(s.minutos for s in self.sesiones)

    def empezar_sesion(self) -> None:
        if self.sesion_abierta is None:
            self.sesiones.append(Sesion(inicio=datetime.now(UTC)))

    def terminar_sesion(self) -> None:
        if sesion := self.sesion_abierta:
            sesion.fin = datetime.now(UTC)

    def de(self, pieza: str) -> EstadoPieza:
        return self.piezas.setdefault(pieza, EstadoPieza())


class NoSePuedeAprobar(ValueError):
    pass


def _ahora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def piezas_del_curso(curso: Curso) -> list[str]:
    """Todas las piezas que existen ahora mismo, en el orden en que se revisan."""
    piezas = ["normas"] if curso.normas else []
    if curso.temario:
        piezas.append("temario")
    if curso.imagen("portada"):
        piezas.append("portada.imagen")
    for x in curso.lecciones:
        n = x.numero
        piezas.append(f"leccion_{n}.texto")
        if curso.practica(n):
            piezas.append(f"leccion_{n}.practica")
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
            return (
                [f"leccion_{n}.voz", f"leccion_{n}.video"],
                [f"leccion_{n}.practica", f"leccion_{n}.test", f"leccion_{n}.imagen"],
            )
        if tipo in ("imagen", "voz"):
            return [f"leccion_{n}.video"], []
    return [], []


def cargar_revision(carpeta: Path) -> Revision:
    ruta = carpeta / ARCHIVO
    if not ruta.exists():
        return Revision()
    return Revision.model_validate_json(ruta.read_text(encoding="utf-8"))


def guardar_revision(revision: Revision, carpeta: Path) -> None:
    escribir_atomico(carpeta / ARCHIVO, revision.model_dump_json(indent=2))


def huella_pieza(curso: Curso, carpeta: Path, pieza: str) -> str:
    """Resumen del contenido de una pieza: lo que lee el alumno y los archivos que ve u oye.

    Los campos con su valor por defecto no entran, para que añadir uno nuevo al esquema no
    tumbe las aprobaciones de los cursos que ya existían.
    """
    nombre, _, tipo = pieza.partition(".")
    n = int(nombre.removeprefix("leccion_")) if nombre.startswith("leccion_") else 0

    def de(lista):
        return next((x for x in lista if x.numero == n), None)

    datos, archivos = [], []
    if pieza == "normas":
        datos = curso.normas
    elif pieza == "temario":
        datos = [curso.temario]
    elif tipo == "imagen":
        datos = [curso.imagen("portada")] if nombre == "portada" else curso.imagenes_leccion(n)
        archivos = [x.archivo for x in datos if x]
    elif tipo == "voz":
        datos = [de(curso.audios)]
        archivos = [x.archivo for x in datos if x]
    elif tipo == "video":
        archivos = [f"leccion_{n}/video_leccion_{n}.mp4"]
    else:
        listas = {"texto": curso.lecciones, "practica": curso.practicas, "test": curso.tests}
        datos = [de(listas[tipo])]
        # Van también las normas que cuenta la lección: si cambia una, lo aprobado con la
        # versión anterior vuelve a pendiente
        leccion = de(curso.lecciones)
        if leccion and curso.normas:
            datos += curso.normas_de(leccion.normas)

    h = hashlib.sha256()
    for x in datos:
        if x is not None:
            contenido = x.model_dump(mode="json", exclude_defaults=True)
            h.update(json.dumps(contenido, ensure_ascii=False, sort_keys=True).encode())
    for archivo in archivos:
        ruta = dentro_del_curso(carpeta, archivo)
        h.update(ruta.read_bytes() if ruta.exists() else b"falta")
    return h.hexdigest()[:16]


def aprobacion_vigente(revision: Revision, curso: Curso, carpeta: Path, pieza: str) -> bool:
    e = revision.piezas.get(pieza)
    return bool(
        e and e.estado == "aprobada" and not e.desactualizada
        and e.huella == huella_pieza(curso, carpeta, pieza)
    )


def caducar_aprobaciones(revision: Revision, curso: Curso, carpeta: Path) -> list[str]:
    """Devuelve a pendiente lo aprobado que ha cambiado por fuera de la app."""
    caducadas = [
        p for p in piezas_del_curso(curso)
        if revision.de(p).estado == "aprobada"
        and not aprobacion_vigente(revision, curso, carpeta, p)
    ]
    for pieza in caducadas:
        e = revision.de(pieza)
        e.estado = "pendiente"
        e.aviso = (
            "Ha cambiado desde que se aprobó: hay que volver a mirarla" if e.huella
            else "Se aprobó con una versión anterior, que no guardaba qué contenido era"
        )
        e.cambiado = _ahora()
    return caducadas


def aprobar(revision: Revision, pieza: str, curso: Curso, carpeta: Path) -> None:
    estado = revision.de(pieza)
    if estado.desactualizada:
        raise NoSePuedeAprobar(
            f"{pieza} está desactualizada: regenérala antes de aprobarla"
        )
    estado.estado = "aprobada"
    estado.aviso = ""
    estado.cambiado = _ahora()
    estado.huella = huella_pieza(curso, carpeta, pieza)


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

    # Montar el vídeo con una narración vieja no lo pone al día
    if pieza.endswith(".video"):
        fuentes = [pieza.replace(".video", tipo) for tipo in (".voz", ".imagen")]
        if any(revision.de(f).desactualizada for f in fuentes):
            estado.desactualizada = True
            estado.aviso = "Regenera antes la narración: el vídeo lleva todavía la antigua"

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
