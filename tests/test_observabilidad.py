from datetime import UTC, datetime, timedelta
from xml.etree import ElementTree as ET

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from minicursos.observabilidad import (
    alertas,
    cascada_svg,
    cuellos_de_botella,
    ejecuciones,
    percentil,
    por_modelo,
)
from minicursos.registro import LlamadaModelo, Registro
from minicursos.trazas import Trazas

INICIO = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)


def llamada(pieza, desde, hasta, operacion="texto", ejecucion="a", error=None, **extra):
    return LlamadaModelo(
        momento=INICIO + timedelta(seconds=hasta), pieza=pieza, operacion=operacion,
        proveedor="p", modelo=f"modelo-{operacion}", latencia_s=hasta - desde, coste_usd=0.01,
        coste_eur=0.01, error=error, ejecucion=ejecucion, **extra,
    )


# temario solo; después texto e imagen a la vez, y la imagen sigue sola al final
LLAMADAS = [
    llamada("temario", 0, 4), llamada("leccion_1.texto", 4, 10),
    llamada("portada.imagen", 4, 13, "imagen"),
]


def test_percentil_es_un_valor_que_se_ha_dado():
    assert percentil([5, 1, 3], 50) == 3
    assert percentil(list(range(1, 101)), 95) == 95
    assert percentil([], 95) == 0


def test_reloj_suma_y_paralelismo():
    [e] = ejecuciones(LLAMADAS)
    assert (e.reloj_s, e.suma_s) == (13, 19)
    assert e.paralelismo == pytest.approx(19 / 13)


def test_cuello_de_botella_es_lo_que_corre_solo():
    [e] = ejecuciones(LLAMADAS)
    assert cuellos_de_botella(e) == [("temario", 4.0), ("portada.imagen", 3.0)]


def test_registros_antiguos_se_separan_por_los_huecos():
    viejas = [x.model_copy(update={"ejecucion": ""}) for x in LLAMADAS]
    viejas.append(llamada("leccion_1.voz", 500, 510, "voz", ejecucion=""))
    assert [len(e.llamadas) for e in ejecuciones(viejas)] == [3, 1]


def test_alertas_de_fallos_y_de_lentitud():
    assert alertas(LLAMADAS) == []
    malas = [llamada("a", 0, 40, error="X: mal"), llamada("a", 40, 80, intento=2)]
    avisos = " ".join(alertas(malas))
    assert "falla 1 de 2" in avisos and "40 s" in avisos
    assert por_modelo(malas)[0].reintentos == 1


def test_la_cascada_es_un_svg_valido_y_escapa_los_errores():
    [e] = ejecuciones([*LLAMADAS, llamada("leccion_1.test", 10, 12, error="E: <b>&")])
    raiz = ET.fromstring(cascada_svg(e))
    textos = [t.text for t in raiz.iter("{http://www.w3.org/2000/svg}text")]
    assert "temario" in textos and "✕ falló" in textos


def test_las_trazas_llevan_modelo_y_coste_pero_no_el_contenido(tmp_path, tabla):
    memoria = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(memoria))
    registro = Registro(tmp_path / "c", tabla, trazas=Trazas(proveedor.get_tracer("t")))
    with registro.seguir("generar curso"), pytest.raises(ValueError):
        with registro.medir("temario", "texto", "simulado", "m"):
            raise ValueError("el texto secreto de la lección")
    hijo, raiz = memoria.get_finished_spans()
    assert raiz.name == "generar curso" and hijo.parent.span_id == raiz.context.span_id
    assert hijo.attributes["gen_ai.request.model"] == "m"
    assert hijo.attributes["error.type"] == "ValueError"
    assert "secreto" not in hijo.to_json()


def test_sin_configurar_no_hay_trazas(monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert not Trazas().activas
