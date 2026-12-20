"""La app de revisión probada con el AppTest de Streamlit, sin navegador y sin red."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from minicursos.config import cargar_precios
from minicursos.generacion.curso import generar_texto_curso
from minicursos.generacion.imagenes import generar_imagenes_curso
from minicursos.generacion.voz import generar_voz_curso
from minicursos.precios import TablaPrecios
from minicursos.proveedores import curso_falso
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, VozSimulada
from minicursos.registro import Registro, guardar_informe

APP = str(Path(__file__).parents[1] / "src" / "minicursos" / "app.py")


@pytest.fixture
def salida(tmp_path, monkeypatch):
    # Sin claves y con la salida en una carpeta temporal (el .env no pisa lo que ya hay)
    monkeypatch.setenv("CARPETA_SALIDA", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "")
    carpeta = tmp_path / "tema-de-prueba"
    carpeta.mkdir()
    datos = cargar_precios()
    registro = Registro(carpeta, TablaPrecios(datos))
    texto = TextoSimulado(curso_falso.responder)
    curso = generar_texto_curso("Tema de prueba", "operarios", carpeta, registro, texto, texto)
    curso = generar_voz_curso(curso, carpeta, registro, VozSimulada())
    generar_imagenes_curso(curso, carpeta, registro, ImagenSimulada())
    guardar_informe(registro, datos)
    return carpeta


def abrir() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def revision(carpeta: Path) -> dict:
    return json.loads((carpeta / "revision.json").read_text(encoding="utf-8"))["piezas"]


def test_la_app_enseña_el_curso_y_el_coste(salida):
    at = abrir()
    assert at.toggle(key="simulado").value is True  # sin claves arranca en simulado
    assert at.title[0].value == curso_falso.temario_falso("Tema de prueba").titulo
    assert at.metric[0].value == "0 de 14"  # sin vídeos: 2 + 3 x 4 piezas
    assert [t.label for t in at.tabs] == [
        "Temario y portada", "Lección 1", "Lección 2", "Lección 3", "Coste y tiempo"
    ]
    assert len(at.dataframe) >= 2


def test_aprobar_y_devolver_a_pendiente(salida):
    at = abrir()
    at.button(key="aprobar_temario").click().run()
    assert not at.exception
    assert revision(salida)["temario"]["estado"] == "aprobada"
    assert at.metric[0].value == "1 de 14"
    at.button(key="pendiente_temario").click().run()
    assert revision(salida)["temario"]["estado"] == "pendiente"


def test_editar_leccion_valida_y_desactualiza_la_voz(salida):
    at = abrir()
    at.toggle(key="editar_leccion_1.texto").set_value(True).run()
    # Un texto demasiado corto no se guarda
    at.text_area(key="sx_leccion_1.texto_0").input("Corto.")
    for i in (1, 2, 3):
        at.text_area(key=f"sx_leccion_1.texto_{i}").input("Corto.")
    next(b for b in at.button if b.label == "Guardar lección").click().run()
    assert not at.exception
    assert any("No se ha guardado" in e.value for e in at.error)

    # Cambiar solo el título sí se guarda, y la voz pasa a desactualizada
    at = abrir()
    at.toggle(key="editar_leccion_1.texto").set_value(True).run()
    at.text_input(key="st_leccion_1.texto_0").input("Título corregido a mano")
    next(b for b in at.button if b.label == "Guardar lección").click().run()
    assert not at.exception
    estados = revision(salida)
    assert estados["leccion_1.texto"]["editada_a_mano"] is True
    assert estados["leccion_1.voz"]["desactualizada"] is True
    assert at.button(key="aprobar_leccion_1.voz").disabled
    assert at.toggle(key="editar_leccion_1.texto").value is False


def test_regenerar_una_imagen_en_simulado(salida):
    at = abrir()
    at.button(key="regenerar_leccion_2.imagen").click().run()
    assert not at.exception
    assert revision(salida)["leccion_2.imagen"]["regeneraciones"] == 1
    llamadas = (salida / "llamadas.jsonl").read_text(encoding="utf-8").splitlines()
    assert sum('"leccion_2.imagen"' in x for x in llamadas) == 2


def test_darle_el_test_a_otro_modelo(salida):
    at = abrir()
    assert any("Ningún otro modelo" in x.value for x in at.info)
    at.button(key="probar_leccion_1.test").click().run()
    assert not at.exception, at.exception
    assert any("Prueba con" in x.value and "con la lección, 5 de 5" in x.value
               for x in at.caption)
    # La prueba se paga como cualquier otra llamada y no cambia el estado del test
    llamadas = (salida / "llamadas.jsonl").read_text(encoding="utf-8")
    assert "leccion_1.prueba_test" in llamadas
    assert revision(salida)["leccion_1.test"]["estado"] == "pendiente"
