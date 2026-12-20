"""Crea los proveedores según el .env. Lo usan la línea de comandos y la app de revisión,
así que los dos generan con los mismos modelos."""

from __future__ import annotations

from dataclasses import dataclass

from minicursos.config import Ajustes
from minicursos.proveedores import curso_falso
from minicursos.proveedores.base import ProveedorImagen, ProveedorTexto, ProveedorVoz
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, VozSimulada

MODELO_AURA = "@cf/deepgram/aura-2-es"


@dataclass
class Proveedores:
    texto: ProveedorTexto
    texto_test: ProveedorTexto
    revisor: ProveedorTexto
    imagen: ProveedorImagen
    voz: ProveedorVoz


def crear_texto(ajustes: Ajustes, simulado: bool) -> tuple[ProveedorTexto, ProveedorTexto]:
    """Proveedor de los borradores y proveedor del test, que puede ser otro modelo."""
    if simulado:
        # Simula los modelos configurados para que el informe enseñe su coste aproximado
        return (
            TextoSimulado(
                curso_falso.responder, proveedor="anthropic",
                modelo=ajustes.claude_modelo_borrador,
            ),
            TextoSimulado(
                curso_falso.responder, proveedor="anthropic", modelo=ajustes.claude_modelo_test
            ),
        )
    # Importo aquí para que los tests y el modo simulado no dependan del SDK
    from minicursos.proveedores.claude import ClaudeTexto

    return (
        ClaudeTexto(
            ajustes.claude_modelo_borrador, ajustes.anthropic_api_key, ajustes.claude_esfuerzo
        ),
        ClaudeTexto(
            ajustes.claude_modelo_test, ajustes.anthropic_api_key, ajustes.claude_esfuerzo
        ),
    )


def crear_revisor(ajustes: Ajustes, simulado: bool) -> ProveedorTexto:
    """El modelo que hace de alumno y responde el test sin ver la solución."""
    if simulado:
        return TextoSimulado(
            curso_falso.responder, proveedor="anthropic", modelo=ajustes.claude_modelo_revisor
        )
    from minicursos.proveedores.claude import ClaudeTexto

    return ClaudeTexto(
        ajustes.claude_modelo_revisor, ajustes.anthropic_api_key, ajustes.claude_esfuerzo
    )


def crear_imagen(ajustes: Ajustes, simulado: bool) -> ProveedorImagen:
    if simulado:
        return ImagenSimulada(proveedor="cloudflare", modelo=ajustes.modelo_imagen)
    from minicursos.proveedores.cloudflare import ClienteCloudflare, CloudflareImagen

    cliente = ClienteCloudflare(ajustes.cloudflare_account_id, ajustes.cloudflare_api_token)
    return CloudflareImagen(cliente, modelo=ajustes.modelo_imagen)


def crear_voz(ajustes: Ajustes, simulado: bool) -> ProveedorVoz:
    if simulado:
        if ajustes.proveedor_voz == "cloudflare":
            return VozSimulada(proveedor="cloudflare", modelo=MODELO_AURA)
        return VozSimulada(proveedor="edge", modelo=ajustes.voz_edge)
    if ajustes.proveedor_voz == "cloudflare":
        from minicursos.proveedores.cloudflare import ClienteCloudflare, CloudflareVoz

        cliente = ClienteCloudflare(ajustes.cloudflare_account_id, ajustes.cloudflare_api_token)
        return CloudflareVoz(cliente, voz=ajustes.voz_cloudflare)
    from minicursos.proveedores.edge import EdgeVoz

    return EdgeVoz(ajustes.voz_edge)


def crear_proveedores(ajustes: Ajustes, simulado: bool) -> Proveedores:
    texto, texto_test = crear_texto(ajustes, simulado)
    return Proveedores(
        texto=texto,
        texto_test=texto_test,
        revisor=crear_revisor(ajustes, simulado),
        imagen=crear_imagen(ajustes, simulado),
        voz=crear_voz(ajustes, simulado),
    )
