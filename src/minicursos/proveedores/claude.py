"""Proveedor de texto con la API de Claude."""

from __future__ import annotations

import anthropic

from minicursos.precios import Uso
from minicursos.proveedores.base import RespuestaTexto


class ClaudeTexto:
    proveedor = "anthropic"

    def __init__(
        self,
        modelo: str,
        api_key: str = "",
        esfuerzo: str = "low",
        cliente: anthropic.Anthropic | None = None,
    ):
        self.modelo = modelo
        self.esfuerzo = esfuerzo
        # Sin clave explícita, el SDK la busca él solo (variable de entorno o sesión de ant).
        # Los reintentos ante errores de red o 429 los hace también el SDK.
        self.cliente = cliente or anthropic.Anthropic(
            api_key=api_key or None, max_retries=2, timeout=180
        )

    def generar_texto(
        self,
        sistema: str,
        mensaje: str,
        *,
        esquema: dict | None = None,
        max_tokens: int = 16000,
    ) -> RespuestaTexto:
        # El esfuerzo controla cuánto piensa el modelo antes de responder. Ese pensamiento
        # se cobra como tokens de salida, así que para borradores lo dejo en "low".
        output_config: dict = {"effort": self.esfuerzo}
        if esquema is not None:
            # Salida estructurada: la API garantiza un JSON con esa forma. Lo que el esquema
            # de la API no admite (mínimos, máximos...) lo sigue comprobando Pydantic después.
            output_config["format"] = {
                "type": "json_schema",
                "schema": anthropic.transform_schema(esquema),
            }

        respuesta = self.cliente.messages.create(
            model=self.modelo,
            max_tokens=max_tokens,
            system=sistema,
            messages=[{"role": "user", "content": mensaje}],
            output_config=output_config,
        )

        texto = "".join(b.text for b in respuesta.content if b.type == "text")
        u = respuesta.usage
        # Los tokens leídos o escritos en caché los cuento como entrada normal: no uso caché
        # a propósito y así, si algún día aparece, el coste estimado peca por arriba
        entrada = (
            u.input_tokens
            + (u.cache_creation_input_tokens or 0)
            + (u.cache_read_input_tokens or 0)
        )
        return RespuestaTexto(
            texto=texto,
            uso=Uso(tokens_entrada=entrada, tokens_salida=u.output_tokens),
            motivo_fin=respuesta.stop_reason or "desconocido",
        )
