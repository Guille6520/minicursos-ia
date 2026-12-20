"""Ajustes del proyecto: variables de entorno (.env) y tabla de precios."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]
RUTA_PRECIOS = RAIZ / "config" / "precios.toml"

# Variables que contienen secretos. El registro las usa para tacharlas de cualquier
# mensaje de error antes de escribirlo en disco.
VARIABLES_SECRETAS = ("ANTHROPIC_API_KEY", "CLOUDFLARE_API_TOKEN")


@dataclass(frozen=True)
class Ajustes:
    anthropic_api_key: str
    claude_modelo_borrador: str
    claude_modelo_test: str
    claude_modelo_revisor: str
    claude_esfuerzo: str
    cloudflare_account_id: str
    cloudflare_api_token: str
    modelo_imagen: str
    proveedor_voz: str
    voz_edge: str
    voz_cloudflare: str
    carpeta_salida: Path

    def secretos(self) -> list[str]:
        return [s for s in (self.anthropic_api_key, self.cloudflare_api_token) if s]

    def __repr__(self) -> str:
        # Que un print() descuidado no saque las claves por pantalla
        return (
            f"Ajustes(borrador={self.claude_modelo_borrador!r}, "
            f"test={self.claude_modelo_test!r}, revisor={self.claude_modelo_revisor!r}, "
            f"imagen={self.modelo_imagen!r}, "
            f"voz={self.proveedor_voz!r}, salida={str(self.carpeta_salida)!r})"
        )


def cargar_ajustes(ruta_env: Path | None = None) -> Ajustes:
    load_dotenv(ruta_env or RAIZ / ".env", override=False)
    entorno = os.environ.get

    proveedor_voz = entorno("PROVEEDOR_VOZ", "edge").strip().lower()
    if proveedor_voz not in ("edge", "cloudflare"):
        raise ValueError(f"PROVEEDOR_VOZ debe ser 'edge' o 'cloudflare', no {proveedor_voz!r}")

    return Ajustes(
        anthropic_api_key=entorno("ANTHROPIC_API_KEY", ""),
        claude_modelo_borrador=entorno("CLAUDE_MODELO_BORRADOR", "claude-haiku-5-5"),
        claude_modelo_test=entorno("CLAUDE_MODELO_TEST", "claude-haiku-5-5"),
        claude_modelo_revisor=entorno("CLAUDE_MODELO_REVISOR", "claude-haiku-5-5"),
        claude_esfuerzo=entorno("CLAUDE_ESFUERZO", "low"),
        cloudflare_account_id=entorno("CLOUDFLARE_ACCOUNT_ID", ""),
        cloudflare_api_token=entorno("CLOUDFLARE_API_TOKEN", ""),
        modelo_imagen=entorno("MODELO_IMAGEN", "@cf/black-forest-labs/flux-1-schnell"),
        proveedor_voz=proveedor_voz,
        voz_edge=entorno("VOZ_EDGE", "es-ES-ElviraNeural"),
        voz_cloudflare=entorno("VOZ_CLOUDFLARE", "diana"),
        carpeta_salida=Path(entorno("CARPETA_SALIDA", "salida")),
    )


def cargar_precios(ruta: Path = RUTA_PRECIOS) -> dict:
    with ruta.open("rb") as f:
        return tomllib.load(f)
