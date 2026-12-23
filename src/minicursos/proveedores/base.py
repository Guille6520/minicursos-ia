"""Interfaces pequeñas de los proveedores.

El resto del código solo conoce estas tres operaciones: generar_texto, generar_imagen y
generar_voz. Cambiar de modelo o de proveedor es cambiar la clase que se instancia,
sin tocar la generación del curso.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, TypeVar

from minicursos.esquemas import Frase
from minicursos.precios import Uso
from minicursos.registro import Operacion, Registro


@dataclass
class RespuestaTexto:
    texto: str
    uso: Uso = field(default_factory=Uso)
    # Por qué paró el modelo. Todo lo que no sea "end_turn" (se quedó sin tokens, se negó)
    # significa que la respuesta no está completa.
    motivo_fin: str = "end_turn"


@dataclass
class RespuestaImagen:
    datos: bytes
    extension: str
    uso: Uso = field(default_factory=Uso)


@dataclass
class RespuestaVoz:
    datos: bytes
    extension: str
    uso: Uso = field(default_factory=Uso)
    # Cuándo se oye cada frase, si el proveedor lo dice. Son los tiempos de los subtítulos.
    frases: list[Frase] = field(default_factory=list)


class ProveedorTexto(Protocol):
    proveedor: str
    modelo: str

    def generar_texto(
        self,
        sistema: str,
        mensaje: str,
        *,
        esquema: dict | None = None,
        max_tokens: int = 16000,
    ) -> RespuestaTexto:
        """Si se pasa un esquema JSON, la respuesta tiene que ser un JSON que lo cumpla."""
        ...


class ProveedorImagen(Protocol):
    proveedor: str
    modelo: str

    def generar_imagen(self, prompt: str) -> RespuestaImagen:
        """Sin tamaño: flux-1-schnell en Cloudflare no lo admite y siempre da 1024x1024.
        El proveedor mide la imagen que llega y la apunta en el uso."""
        ...


class ProveedorVoz(Protocol):
    proveedor: str
    modelo: str

    def generar_voz(self, texto: str) -> RespuestaVoz: ...


R = TypeVar("R", RespuestaTexto, RespuestaImagen, RespuestaVoz)


def llamar_registrando(
    registro: Registro,
    pieza: str,
    operacion: Operacion,
    proveedor: ProveedorTexto | ProveedorImagen | ProveedorVoz,
    llamada: Callable[[], R],
    intento: int = 1,
) -> R:
    """Ejecuta la llamada al modelo y deja constancia de ella en el registro.

    Ejemplo:
        llamar_registrando(reg, "leccion_1.texto", "texto", claude,
                           lambda: claude.generar_texto(sistema, mensaje))
    """
    with registro.medir(pieza, operacion, proveedor.proveedor, proveedor.modelo, intento) as m:
        respuesta = llamada()
        m.uso = respuesta.uso
    return respuesta
