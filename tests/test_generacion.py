import json

import pytest

from minicursos.esquemas import Curso, Temario
from minicursos.generacion.curso import cargar_curso, generar_texto_curso, nombre_carpeta
from minicursos.generacion.validado import GeneracionFallida, generar_validado
from minicursos.proveedores import curso_falso
from minicursos.proveedores.base import RespuestaTexto
from minicursos.proveedores.simulado import TextoSimulado


def test_nombre_carpeta_sin_tildes():
    assert nombre_carpeta("Prevención de riesgos en almacén") == "prevencion-de-riesgos-en-almacen"
    assert nombre_carpeta("¡¿?!") == "curso"


def test_valido_a_la_primera(registro):
    texto = TextoSimulado([curso_falso.temario_falso("Tema").model_dump_json()])
    temario = generar_validado(registro, "temario", texto, Temario, "sis", "pide")
    assert isinstance(temario, Temario)
    assert len(registro.leer()) == 1


def test_reintenta_con_el_error_y_acierta(registro):
    malo = json.dumps({"titulo": "T"})
    bueno = curso_falso.temario_falso("Tema").model_dump_json()
    texto = TextoSimulado([malo, bueno])

    temario = generar_validado(registro, "temario", texto, Temario, "sis", "pide el temario")
    assert temario.titulo == "Tema"

    # El segundo mensaje lleva la respuesta anterior y lo que falló
    _, segundo = texto.llamadas[1]
    assert "no era válida" in segundo
    assert "lecciones" in segundo
    assert malo in segundo

    llamadas = registro.leer()
    assert [x.intento for x in llamadas] == [1, 2]
    assert llamadas[0].error and "ValidationError" in llamadas[0].error
    assert llamadas[1].error is None


def test_falla_tras_dos_intentos(registro):
    texto = TextoSimulado(["esto no es json"])
    with pytest.raises(GeneracionFallida, match="temario"):
        generar_validado(registro, "temario", texto, Temario, "sis", "pide")
    assert len(registro.leer()) == 2


def test_respuesta_cortada_se_reintenta(registro):
    bueno = curso_falso.temario_falso("Tema").model_dump_json()

    class Cortado(TextoSimulado):
        def generar_texto(self, *a, **k):
            r = super().generar_texto(*a, **k)
            if len(self.llamadas) == 1:
                return RespuestaTexto(texto=r.texto[:50], uso=r.uso, motivo_fin="max_tokens")
            return r

    texto = Cortado([bueno])
    assert generar_validado(registro, "temario", texto, Temario, "sis", "pide")
    assert "max_tokens" in registro.leer()[0].error


def test_curso_completo_simulado(tmp_path, registro):
    texto = TextoSimulado(curso_falso.responder)
    carpeta = tmp_path / "curso"
    curso = generar_texto_curso(
        "Prevención de riesgos en almacén", "operarios nuevos", carpeta, registro, texto, texto
    )

    assert len(curso.lecciones) == 3
    assert [t.numero for t in curso.tests] == [1, 2, 3]
    # 1 temario + 3 lecciones + 3 tests
    assert len(registro.leer()) == 10  # temario, y texto, práctica y test por lección
    piezas = {x.pieza for x in registro.leer()}
    assert {"temario", "leccion_2.texto", "leccion_3.test"} <= piezas

    guardado = cargar_curso(carpeta)
    assert guardado == curso
    assert isinstance(guardado, Curso)


def test_cli_generar_simulado(tmp_path, capsys):
    from minicursos import cli

    carpeta = tmp_path / "almacen"
    assert cli.main([
        "generar", "--tema", "Prevención de riesgos en almacén",
        "--publico", "operarios nuevos", "--carpeta", str(carpeta), "--simulado",
    ]) == 0
    salida = capsys.readouterr().out
    assert "Lección 3" in salida
    assert "llamadas: 16 (errores: 0)" in salida
    assert (carpeta / "curso.json").exists()
    informe = json.loads((carpeta / "informe.json").read_text(encoding="utf-8"))
    assert informe["total"]["coste_usd"] > 0


def test_repartir_correctas_cubre_las_cuatro_posiciones():
    from minicursos.generacion.curso import repartir_correctas
    from minicursos.proveedores.curso_falso import test_falso

    original = test_falso(1)
    # Todas las correctas en la misma posición, como hacen a veces los modelos
    for p in original.preguntas:
        p.correcta = 1
    repartido = repartir_correctas(original, "semilla")

    assert {p.correcta for p in repartido.preguntas} == {0, 1, 2, 3}
    for antes, despues in zip(original.preguntas, repartido.preguntas, strict=True):
        # La respuesta correcta sigue siendo el mismo texto y no se pierde ninguna opción
        assert despues.opciones[despues.correcta] == antes.opciones[antes.correcta]
        assert sorted(despues.opciones) == sorted(antes.opciones)
    # Misma semilla, mismo resultado
    assert repartir_correctas(original, "semilla") == repartido


def test_prompt_de_leccion_lleva_temario_y_cierre():
    from minicursos.generacion import prompts
    from minicursos.proveedores.curso_falso import temario_falso

    t = temario_falso("Tema de prueba")
    p1 = prompts.leccion(t, t.lecciones[0], [], "operarios")
    assert "3. Lección de prueba 3" in p1
    assert 'es "Lección de prueba 2"' in p1
    p3 = prompts.leccion(t, t.lecciones[2], [], "operarios")
    assert "última lección" in p3


def test_error_del_proveedor_antes_de_responder_no_rompe_el_reintento(registro):
    import json

    from minicursos.esquemas import Temario
    from minicursos.generacion.validado import GeneracionFallida, generar_validado
    from minicursos.proveedores.simulado import TextoSimulado

    def falla(sistema, mensaje, esquema):
        raise json.JSONDecodeError("roto", "", 0)

    with pytest.raises(GeneracionFallida):
        generar_validado(registro, "temario", TextoSimulado(falla), Temario, "s", "m")
    assert [x.intento for x in registro.leer()] == [1, 2]
