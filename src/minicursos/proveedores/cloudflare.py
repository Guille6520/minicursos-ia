"""Proveedores de Cloudflare Workers AI, por su API REST.

Uso la librería estándar (urllib) en vez de añadir un cliente HTTP más: son peticiones
POST sencillas y así hay una dependencia menos.
"""

from __future__ import annotations

import base64
import io
import json
import time
import urllib.error
import urllib.request

from PIL import Image

from minicursos.precios import Uso
from minicursos.proveedores.base import RespuestaImagen, RespuestaVoz

URL_BASE = "https://api.cloudflare.com/client/v4/accounts/{cuenta}/ai/run/{modelo}"


class ErrorCloudflare(RuntimeError):
    pass


class ClienteCloudflare:
    def __init__(self, cuenta: str, token: str, timeout: float = 120, reintentos: int = 2):
        if not cuenta or not token:
            raise ErrorCloudflare("Faltan CLOUDFLARE_ACCOUNT_ID o CLOUDFLARE_API_TOKEN en el .env")
        self.cuenta = cuenta
        self._token = token
        self.timeout = timeout
        self.reintentos = reintentos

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
        for intento in range(self.reintentos + 1):
            try:
                with urllib.request.urlopen(peticion, timeout=self.timeout) as r:
                    return r.headers.get("Content-Type", ""), r.read()
            except urllib.error.HTTPError as e:
                # Los 429 y los 5xx suelen ser pasajeros: espero y repito. Un 4xx de otro
                # tipo (entrada mal formada, token sin permiso) no se arregla repitiendo.
                if (e.code == 429 or e.code >= 500) and intento < self.reintentos:
                    time.sleep(2 * (intento + 1))
                    continue
                # El cuerpo del error trae el motivo (límite diario, token sin permiso...).
                # El token va en una cabecera de la petición, no en la respuesta.
                detalle = e.read()[:500].decode(errors="replace")
                raise ErrorCloudflare(f"HTTP {e.code} en {modelo}: {detalle}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                # Cortes de red y esperas agotadas: también suelen ser pasajeros
                if intento < self.reintentos:
                    time.sleep(2 * (intento + 1))
                    continue
                raise ErrorCloudflare(f"Sin conexión con {modelo}: {e}") from None
        raise AssertionError("no se llega aquí")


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


class CloudflareImagen:
    proveedor = "cloudflare"

    def __init__(
        self,
        cliente: ClienteCloudflare,
        modelo: str = "@cf/black-forest-labs/flux-1-schnell",
        pasos: int = 4,
    ):
        self.cliente = cliente
        self.modelo = modelo
        # schnell admite hasta 8 pasos; 4 es su valor por defecto y cada paso se cobra
        self.pasos = pasos

    def generar_imagen(self, prompt: str) -> RespuestaImagen:
        _, cuerpo = self.cliente.ejecutar(self.modelo, {"prompt": prompt, "steps": self.pasos})
        try:
            datos = base64.b64decode(json.loads(cuerpo)["result"]["image"])
            with Image.open(io.BytesIO(datos)) as im:
                ancho, alto = im.size
                formato = (im.format or "").lower()
        except (KeyError, ValueError, OSError) as e:
            raise ErrorCloudflare(f"Respuesta de imagen inesperada: {cuerpo[:200]!r}") from e

        extension = {"jpeg": "jpg", "png": "png", "webp": "webp"}.get(formato)
        if extension is None:
            raise ErrorCloudflare(f"Formato de imagen no previsto: {formato}")
        return RespuestaImagen(
            datos=datos,
            extension=extension,
            uso=Uso(ancho=ancho, alto=alto, pasos=self.pasos),
        )
