"""Trazas de OpenTelemetry, para quien ya tenga un Grafana, un Jaeger o un Langfuse.

Es opcional. Sin configurar nada, el registro local (llamadas.jsonl) basta y aquí no pasa
nada. Con OTEL_EXPORTER_OTLP_ENDPOINT y el extra instalado (`uv sync --extra otel`), cada
generación es una traza y cada llamada a un modelo, un tramo con las convenciones de
OpenTelemetry para IA generativa (gen_ai.*).

Nunca se envían los prompts ni las respuestas: solo qué modelo, cuánto tardó, cuánto gastó
y si falló.
"""

from __future__ import annotations

import os
import warnings
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from minicursos.registro import LlamadaModelo

OPERACIONES = {"texto": "chat", "imagen": "generate_content", "voz": "generate_content"}


def _trazador_configurado():
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return None
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        warnings.warn(
            "OTEL_EXPORTER_OTLP_ENDPOINT está puesto pero falta OpenTelemetry: "
            "instálalo con 'uv sync --extra otel'. Sigo sin enviar trazas.",
            stacklevel=2,
        )
        return None
    proveedor = trace.get_tracer_provider()
    if not isinstance(proveedor, TracerProvider):
        proveedor = TracerProvider(resource=Resource.create({"service.name": "minicursos-ia"}))
        proveedor.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(proveedor)
    return proveedor.get_tracer("minicursos")


class Trazas:
    def __init__(self, trazador=None):
        self._trazador = trazador if trazador is not None else _trazador_configurado()
        self._raiz = None

    @property
    def activas(self) -> bool:
        return self._trazador is not None

    def empezar(self, nombre: str, ejecucion: str) -> None:
        if self.activas:
            self._raiz = self._trazador.start_span(
                nombre, attributes={"minicursos.ejecucion": ejecucion}
            )

    def terminar(self, error: str | None = None) -> None:
        if self._raiz is None:
            return
        if error:
            self._marcar_error(self._raiz, error)
        self._raiz.end()
        self._raiz = None

    def llamada(self, x: LlamadaModelo) -> None:
        """Los hilos no comparten el contexto de OpenTelemetry, así que el tramo padre se
        pasa a mano y las horas salen del propio registro."""
        if not self.activas:
            return
        from opentelemetry import trace

        contexto = trace.set_span_in_context(self._raiz) if self._raiz else None
        fin = int(x.momento.timestamp() * 1e9)
        tramo = self._trazador.start_span(
            f"{x.operacion} {x.pieza}",
            context=contexto,
            start_time=fin - int(x.latencia_s * 1e9),
            attributes={
                "gen_ai.operation.name": OPERACIONES.get(x.operacion, x.operacion),
                "gen_ai.provider.name": x.proveedor,
                "gen_ai.request.model": x.modelo,
                "gen_ai.usage.input_tokens": x.tokens_entrada,
                "gen_ai.usage.output_tokens": x.tokens_salida,
                "minicursos.pieza": x.pieza,
                "minicursos.intento": x.intento,
                "minicursos.coste_eur": x.coste_eur,
                "minicursos.ejecucion": x.ejecucion,
            },
        )
        if x.error:
            self._marcar_error(tramo, x.error)
        tramo.end(end_time=fin)

    @staticmethod
    def _marcar_error(tramo, error: str) -> None:
        from opentelemetry.trace import Status, StatusCode

        # Solo el tipo: el mensaje de una validación puede llevar trozos del curso
        tipo = error.split(":", 1)[0]
        tramo.set_attribute("error.type", tipo)
        tramo.set_status(Status(StatusCode.ERROR, tipo))
