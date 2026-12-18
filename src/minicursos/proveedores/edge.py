"""Voz con Edge TTS. Es gratis y no pide cuenta, pero no es un servicio oficial: usa el
lector en voz alta del navegador Edge. Si un día deja de funcionar, la alternativa es
aura-2-es en Cloudflare, detrás de la misma interfaz."""

from __future__ import annotations

import edge_tts

from minicursos.precios import Uso
from minicursos.proveedores.base import RespuestaVoz


class SinAudio(RuntimeError):
    pass


class EdgeVoz:
    proveedor = "edge"

    def __init__(self, voz: str = "es-ES-ElviraNeural", velocidad: str = "+0%"):
        # En Edge el "modelo" es la voz; así queda en el registro cuál se usó
        self.modelo = voz
        self.velocidad = velocidad

    def generar_voz(self, texto: str) -> RespuestaVoz:
        # La librería ya reintenta dos veces si el servicio corta la conexión
        comunicacion = edge_tts.Communicate(texto, self.modelo, rate=self.velocidad)
        datos = b"".join(
            trozo["data"] for trozo in comunicacion.stream_sync() if trozo["type"] == "audio"
        )
        if not datos:
            raise SinAudio("Edge TTS terminó sin devolver audio")
        return RespuestaVoz(datos=datos, extension="mp3", uso=Uso(caracteres=len(texto)))
