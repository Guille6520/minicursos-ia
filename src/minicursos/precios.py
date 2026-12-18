"""Cálculo del coste estimado de una llamada a partir de config/precios.toml."""

from __future__ import annotations

import math
from dataclasses import dataclass


class PrecioDesconocido(KeyError):
    """El modelo no está en precios.toml. Prefiero fallar a inventarme un precio."""


@dataclass
class Uso:
    """Lo que se ha consumido en una llamada. Cada proveedor rellena lo suyo."""

    tokens_entrada: int = 0
    tokens_salida: int = 0
    caracteres: int = 0
    ancho: int = 0
    alto: int = 0
    pasos: int = 0


@dataclass
class Coste:
    usd: float
    eur: float
    neuronas: float | None = None


class TablaPrecios:
    def __init__(self, datos: dict):
        self.datos = datos
        self.usd_por_eur = float(datos["cambio"]["usd_por_eur"])

    def _a_coste(self, usd: float, neuronas: float | None = None) -> Coste:
        return Coste(usd=usd, eur=usd / self.usd_por_eur, neuronas=neuronas)

    def _bloque(self, proveedor: str, modelo: str) -> dict:
        try:
            return self.datos[proveedor][modelo]
        except KeyError as e:
            raise PrecioDesconocido(f"No tengo precio para {proveedor}/{modelo}") from e

    def calcular(self, proveedor: str, modelo: str, uso: Uso) -> Coste:
        # Lo que se hace en local (montar el vídeo con ffmpeg) no cuesta nada: solo se mide
        if proveedor in ("simulado", "local"):
            return self._a_coste(0.0)

        if proveedor == "anthropic":
            p = self._bloque(proveedor, modelo)
            usd = (
                uso.tokens_entrada * p["entrada_usd_mtok"]
                + uso.tokens_salida * p["salida_usd_mtok"]
            ) / 1_000_000
            return self._a_coste(usd)

        if proveedor == "cloudflare":
            p = self._bloque(proveedor, modelo)
            neuronas = self._neuronas_cloudflare(p, uso)
            usd = neuronas * self.datos["cloudflare"]["usd_por_1000_neuronas"] / 1000
            return self._a_coste(usd, neuronas)

        if proveedor == "edge":
            usd = uso.caracteres * self.datos["edge"]["usd_por_1000_caracteres"] / 1000
            return self._a_coste(usd)

        raise PrecioDesconocido(f"Proveedor desconocido: {proveedor}")

    @staticmethod
    def _neuronas_cloudflare(p: dict, uso: Uso) -> float:
        if "neuronas_por_1000_caracteres" in p:
            return uso.caracteres * p["neuronas_por_1000_caracteres"] / 1000
        if "neuronas_por_tile_512" in p:
            # Cloudflare cobra por cada trozo de 512x512 de la imagen de salida más un tanto
            # por paso. La página no dice cómo redondea; supongo que hacia arriba
            # para no quedarme corto
            tiles = math.ceil(uso.ancho / 512) * math.ceil(uso.alto / 512)
            return tiles * p["neuronas_por_tile_512"] + uso.pasos * p["neuronas_por_paso"]
        raise PrecioDesconocido("El bloque de precio de Cloudflare no tiene unidad conocida")
