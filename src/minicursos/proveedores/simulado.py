"""Proveedores falsos para los tests y para probar el flujo sin gastar.

No hacen ninguna llamada de red. Devuelven siempre lo mismo para que los tests sean
repetibles, y pueden fallar a propósito para probar los reintentos.
"""

from __future__ import annotations

import io
from collections.abc import Callable

from PIL import Image

from minicursos.audio import silencio_mp3
from minicursos.precios import Uso
from minicursos.proveedores.base import RespuestaImagen, RespuestaTexto, RespuestaVoz


def jpeg_gris(ancho: int = 1024, alto: int = 1024) -> bytes:
    """JPEG liso del mismo tamaño que los de flux-1-schnell, para que el coste cuadre."""
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), (128, 128, 128)).save(salida, "JPEG", quality=60)
    return salida.getvalue()


class ErrorSimulado(RuntimeError):
    pass


def _contar_tokens(texto: str) -> int:
    # Aproximación tosca: una palabra, un token. Solo sirve para que el informe no salga a cero
    return len(texto.split())


class TextoSimulado:
    def __init__(
        self,
        respuestas: list[str] | Callable[[str, str, dict | None], str] | None = None,
        fallos_iniciales: int = 0,
        proveedor: str = "simulado",
        modelo: str = "texto-simulado",
    ):
        # Con proveedor y modelo reales, el registro calcula el coste como si la llamada
        # hubiera ido al modelo de verdad. Útil para ver cómo quedará el informe.
        self.proveedor = proveedor
        self.modelo = modelo
        self._respuestas = respuestas or ["Texto de prueba."]
        self._fallos_pendientes = fallos_iniciales
        self.llamadas: list[tuple[str, str]] = []

    def generar_texto(
        self,
        sistema: str,
        mensaje: str,
        *,
        esquema: dict | None = None,
        max_tokens: int = 16000,
    ) -> RespuestaTexto:
        self.llamadas.append((sistema, mensaje))
        if self._fallos_pendientes > 0:
            self._fallos_pendientes -= 1
            raise ErrorSimulado("fallo provocado en el proveedor simulado")

        if callable(self._respuestas):
            texto = self._respuestas(sistema, mensaje, esquema)
        else:
            # Va devolviendo las respuestas en orden y repite la última cuando se acaban
            i = min(len(self.llamadas) - 1, len(self._respuestas) - 1)
            texto = self._respuestas[i]

        uso = Uso(
            tokens_entrada=_contar_tokens(sistema) + _contar_tokens(mensaje),
            tokens_salida=_contar_tokens(texto),
        )
        return RespuestaTexto(texto=texto, uso=uso)


class ImagenSimulada:
    def __init__(self, proveedor: str = "simulado", modelo: str = "imagen-simulada"):
        self.proveedor = proveedor
        self.modelo = modelo

    def generar_imagen(self, prompt: str) -> RespuestaImagen:
        return RespuestaImagen(
            datos=jpeg_gris(), extension="jpg", uso=Uso(ancho=1024, alto=1024, pasos=4)
        )


class VozSimulada:
    def __init__(self, proveedor: str = "simulado", modelo: str = "voz-simulada"):
        self.proveedor = proveedor
        self.modelo = modelo

    def generar_voz(self, texto: str) -> RespuestaVoz:
        # Silencio con el mismo formato que Edge y aura, y con una duración parecida
        # a la de la lectura real (unos 15 caracteres por segundo)
        return RespuestaVoz(
            datos=silencio_mp3(len(texto) / 15),
            extension="mp3",
            uso=Uso(caracteres=len(texto)),
        )
