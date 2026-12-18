"""Proveedores de Cloudflare Workers AI, por su API REST.

Uso la librería estándar (urllib) en vez de añadir un cliente HTTP más: son peticiones
POST sencillas y así hay una dependencia menos.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from minicursos.precios import Uso
from minicursos.proveedores.base import RespuestaVoz

URL_BASE = "https://api.cloudflare.com/client/v4/accounts/{cuenta}/ai/run/{modelo}"


class ErrorCloudflare(RuntimeError):
    pass


class ClienteCloudflare:
    def __init__(self, cuenta: str, token: str, timeout: float = 120):
        if not cuenta or not token:
            raise ErrorCloudflare("Faltan CLOUDFLARE_ACCOUNT_ID o CLOUDFLARE_API_TOKEN en el .env")
        self.cuenta = cuenta
        self._token = token
        self.timeout = timeout

    def ejecutar(self, modelo: str, cuerpo: dict) -> tuple[str, bytes]:
        """Devuelve el tipo de contenido y los bytes de la respuesta."""
        peticion = urllib.request.Request(
            URL_BASE.format(cuenta=self.cuenta, modelo=modelo),
            data=json.dumps(cuerpo).encode(),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(peticion, timeout=self.timeout) as r:
                return r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            # El cuerpo del error trae el motivo (límite diario, token sin permiso...).
            # El token va en una cabecera de la petición, no en la respuesta.
            detalle = e.read()[:500].decode(errors="replace")
            raise ErrorCloudflare(f"HTTP {e.code} en {modelo}: {detalle}") from None


class CloudflareVoz:
    proveedor = "cloudflare"

    def __init__(
        self,
        cliente: ClienteCloudflare,
        voz: str = "diana",
        modelo: str = "@cf/deepgram/aura-2-es",
    ):
        self.cliente = cliente
        self.modelo = modelo
        self.voz = voz

    def generar_voz(self, texto: str) -> RespuestaVoz:
        tipo, datos = self.cliente.ejecutar(
            self.modelo, {"text": texto, "speaker": self.voz, "encoding": "mp3"}
        )
        if not tipo.startswith("audio/"):
            raise ErrorCloudflare(f"Esperaba audio y llegó {tipo}: {datos[:200]!r}")
        return RespuestaVoz(datos=datos, extension="mp3", uso=Uso(caracteres=len(texto)))
