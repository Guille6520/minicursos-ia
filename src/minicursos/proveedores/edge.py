"""Voz con Edge TTS. Es gratis y no pide cuenta, pero no es un servicio oficial: usa el
lector en voz alta del navegador Edge. Si un día deja de funcionar, la alternativa es
aura-2-es en Cloudflare, detrás de la misma interfaz."""

from __future__ import annotations

import time

import edge_tts
from aiohttp import ClientError

from minicursos.esquemas import Frase
from minicursos.precios import Uso
from minicursos.proveedores.base import RespuestaVoz


class SinAudio(RuntimeError):
    pass


class EdgeVoz:
    proveedor = "edge"

    def __init__(
        self, voz: str = "es-ES-ElviraNeural", velocidad: str = "+0%", reintentos: int = 2
    ):
        # En Edge el "modelo" es la voz; así queda en el registro cuál se usó
        self.modelo = voz
        self.velocidad = velocidad
        self.reintentos = reintentos

    def generar_voz(self, texto: str) -> RespuestaVoz:
        # La librería solo reintenta si el servicio corta antes de mandar audio; un fallo al
        # conectar tumbaría la lección entera
        for intento in range(self.reintentos + 1):
            try:
                return self._pedir(texto)
            except (ClientError, TimeoutError, ConnectionError, SinAudio):
                if intento == self.reintentos:
                    raise
                time.sleep(2 * (intento + 1))
        raise AssertionError("no se llega aquí")

    def _pedir(self, texto: str) -> RespuestaVoz:
        comunicacion = edge_tts.Communicate(texto, self.modelo, rate=self.velocidad)
        datos = b""
        frases = []
        for trozo in comunicacion.stream_sync():
            if trozo["type"] == "audio":
                datos += trozo["data"]
            elif trozo["type"] == "SentenceBoundary":
                # Edge da los tiempos en unidades de 100 nanosegundos
                inicio = trozo["offset"] / 1e7
                frases.append(Frase(
                    texto=trozo["text"], inicio_s=round(inicio, 3),
                    fin_s=round(inicio + trozo["duration"] / 1e7, 3),
                ))
        if not datos:
            raise SinAudio("Edge TTS terminó sin devolver audio")
        return RespuestaVoz(
            datos=datos, extension="mp3", uso=Uso(caracteres=len(texto)), frases=frases
        )
