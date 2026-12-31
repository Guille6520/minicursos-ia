"""Pedir al modelo un JSON, validarlo con Pydantic y reintentar una vez si no cuadra."""

from __future__ import annotations

import json
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from minicursos.proveedores.base import ProveedorTexto
from minicursos.registro import Registro

M = TypeVar("M", bound=BaseModel)

INTENTOS = 2


class RespuestaIncompleta(ValueError):
    """El modelo paró antes de terminar (sin tokens, o se negó a responder)."""


class GeneracionFallida(RuntimeError):
    def __init__(self, pieza: str, motivo: str):
        super().__init__(f"No he conseguido una respuesta válida para {pieza}: {motivo}")
        self.pieza = pieza
        self.motivo = motivo


def _resumir_error(e: Exception) -> str:
    if isinstance(e, ValidationError):
        # Solo la ubicación y el mensaje; el valor entero puede ser una lección completa
        return "\n".join(
            f"- {'.'.join(str(p) for p in err['loc']) or '(raíz)'}: {err['msg']}"
            for err in e.errors()
        )
    return f"- {e}"


# Campos que solo tienen sentido en un curso con documentos
CAMPOS_NORMAS = ("normas", "norma", "sin_cubrir")


def esquema_curso(modelo: type[BaseModel], con_normas: bool) -> dict:
    """El esquema que ve el modelo. Sin documentos, los campos de las normas no están: si los
    viera, los rellenaría con algo. Con documentos son obligatorios, para que no se los salte."""
    esquema = modelo.model_json_schema()
    for parte in (esquema, *esquema.get("$defs", {}).values()):
        campos = parte.get("properties", {})
        for nombre in CAMPOS_NORMAS:
            if nombre not in campos:
                continue
            if con_normas:
                campos[nombre].pop("default", None)
                parte.setdefault("required", []).append(nombre)
            else:
                del campos[nombre]
    return esquema


def generar_validado(
    registro: Registro,
    pieza: str,
    proveedor: ProveedorTexto,
    modelo: type[M],
    sistema: str,
    mensaje: str,
    max_tokens: int = 16000,
    esquema: dict | None = None,
) -> M:
    esquema = esquema or modelo.model_json_schema()
    peticion = mensaje
    ultimo_error = ""

    for intento in range(1, INTENTOS + 1):
        r = None
        try:
            # La validación va dentro de la medición para que, si falla, el registro
            # apunte la llamada con su coste y con el motivo del fallo
            with registro.medir(
                pieza, "texto", proveedor.proveedor, proveedor.modelo, intento
            ) as m:
                r = proveedor.generar_texto(
                    sistema, peticion, esquema=esquema, max_tokens=max_tokens
                )
                m.uso = r.uso
                if r.motivo_fin != "end_turn":
                    raise RespuestaIncompleta(f"el modelo paró por '{r.motivo_fin}'")
                return modelo.model_validate_json(r.texto)
        except (ValidationError, RespuestaIncompleta, json.JSONDecodeError) as e:
            ultimo_error = _resumir_error(e)
            # En el reintento le enseño al modelo su respuesta y qué estaba mal
            # Si el fallo llegó antes de tener respuesta, no hay nada que enseñarle
            anterior = f"Respuesta anterior:\n{r.texto}\n\n" if r is not None else ""
            peticion = (
                f"{mensaje}\n\n"
                f"Tu respuesta anterior no era válida por esto:\n{ultimo_error}\n\n"
                f"{anterior}Devuelve la respuesta completa corregida."
            )

    raise GeneracionFallida(pieza, ultimo_error)
