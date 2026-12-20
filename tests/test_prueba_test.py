"""La prueba del test con otro modelo, sin red: el alumno simulado elige siempre la
primera opción sin la lección y la buena con ella."""

import pytest

from minicursos import cli
from minicursos.calidad import AVISO_CON_LECCION, AVISO_SIN_LECCION, avisos_pregunta
from minicursos.esquemas import PruebaTest, RespuestasTest
from minicursos.generacion.curso import cargar_curso, generar_texto_curso
from minicursos.generacion.prueba_test import (
    huella_test,
    probar_tests_curso,
    prueba_vigente,
)
from minicursos.generacion.regenerar import editar_test, regenerar
from minicursos.proveedores import curso_falso
from minicursos.proveedores.fabrica import Proveedores
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, VozSimulada


@pytest.fixture
def curso(tmp_path, registro):
    carpeta = tmp_path / "curso"
    carpeta.mkdir(exist_ok=True)
    texto = TextoSimulado(curso_falso.responder)
    c = generar_texto_curso("Tema de prueba", "operarios", carpeta, registro, texto, texto)
    return c, carpeta


def test_respuestas_fuera_de_rango():
    with pytest.raises(ValueError):
        RespuestasTest(respuestas=[0, 1, 2, 3, 4])
    with pytest.raises(ValueError):
        RespuestasTest(respuestas=[0, 1, 2])


def test_probar_los_tres_tests(curso, registro):
    c, carpeta = curso
    revisor = TextoSimulado(curso_falso.responder, modelo="revisor-simulado")
    probar_tests_curso(c, carpeta, registro, revisor)

    # Dos llamadas por lección: sin la lección y con ella
    assert len(revisor.llamadas) == 6
    sistema, sin_leccion = revisor.llamadas[0]
    assert "Texto de la lección" not in sin_leccion
    # El alumno nunca ve la clave ni la explicación
    assert "correcta" not in sin_leccion and c.tests[0].preguntas[0].explicacion not in sin_leccion

    guardado = cargar_curso(carpeta)
    assert [p.numero for p in guardado.pruebas_test] == [1, 2, 3]
    for t in guardado.tests:
        prueba = prueba_vigente(guardado, t.numero)
        assert prueba.modelo == "revisor-simulado"
        assert prueba.con_leccion == [p.correcta for p in t.preguntas]
        for i, p in enumerate(t.preguntas):
            avisos = avisos_pregunta(t, i, prueba)
            # Sin la lección elige la primera: solo acierta si la correcta va primero
            assert (AVISO_SIN_LECCION in avisos) == (p.correcta == 0)
            assert AVISO_CON_LECCION not in avisos


def test_fallar_con_la_leccion_avisa_de_la_clave(curso):
    c, _ = curso
    t = c.tests[0]
    mal = [(p.correcta + 1) % 4 for p in t.preguntas]
    prueba = PruebaTest(
        numero=1, modelo="x", huella=huella_test(t), sin_leccion=mal, con_leccion=mal
    )
    for i in range(len(t.preguntas)):
        assert avisos_pregunta(t, i, prueba) == [AVISO_CON_LECCION]


def test_editar_el_test_deja_la_prueba_sin_valor(curso, registro):
    c, carpeta = curso
    probar_tests_curso(c, carpeta, registro, TextoSimulado(curso_falso.responder))
    nuevo = c.tests[0].model_copy(deep=True)
    nuevo.preguntas[0].enunciado = "Un enunciado distinto al original?"
    editar_test(c, carpeta, nuevo)
    assert prueba_vigente(c, 1) is None
    assert c.prueba_test(1) is not None  # la antigua se guarda, pero no se usa
    assert prueba_vigente(c, 2) is not None


def test_regenerar_el_test_lo_vuelve_a_probar(curso, registro):
    c, carpeta = curso
    texto = TextoSimulado(curso_falso.responder)
    revisor = TextoSimulado(curso_falso.responder)
    p = Proveedores(
        texto=texto, texto_test=texto, revisor=revisor,
        imagen=ImagenSimulada(), voz=VozSimulada(),
    )
    regenerar("leccion_2.test", c, carpeta, registro, p)
    assert len(revisor.llamadas) == 2
    assert prueba_vigente(cargar_curso(carpeta), 2) is not None


def test_cli_probar_test_simulado(curso, capsys):
    _, carpeta = curso
    assert cli.main(["probar-test", str(carpeta), "--simulado"]) == 0
    salida = capsys.readouterr().out
    assert "Lección 3" in salida and "con la lección, 5 de 5" in salida
    assert "leccion_1.prueba_test" in salida  # el coste aparece en el informe


def test_si_se_aciertan_todas_sin_leccion_hay_un_solo_aviso(curso):
    from minicursos.calidad import AVISO_TEST_SIN_LECCION, avisos_test

    c, _ = curso
    t = c.tests[0]
    correctas = [p.correcta for p in t.preguntas]
    prueba = PruebaTest(
        numero=1, modelo="x", huella=huella_test(t), sin_leccion=correctas, con_leccion=correctas
    )
    avisos = avisos_test(t, prueba)
    assert avisos == ["Test: " + AVISO_TEST_SIN_LECCION]
