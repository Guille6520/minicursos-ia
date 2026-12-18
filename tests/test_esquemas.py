import pytest
from pydantic import ValidationError

from minicursos.esquemas import Leccion, Pregunta, Seccion, Temario
from minicursos.proveedores.curso_falso import leccion_falsa, temario_falso, test_falso


def test_curso_falso_es_valido():
    assert len(temario_falso("Tema").lecciones) == 3
    assert 320 <= leccion_falsa(1).palabras <= 520
    assert len(test_falso(1).preguntas) == 5


def test_temario_exige_tres_lecciones_en_orden():
    datos = temario_falso("Tema").model_dump()
    datos["lecciones"] = datos["lecciones"][:2]
    with pytest.raises(ValidationError):
        Temario.model_validate(datos)

    datos = temario_falso("Tema").model_dump()
    datos["lecciones"][0]["numero"], datos["lecciones"][1]["numero"] = 2, 1
    with pytest.raises(ValidationError, match="numeradas"):
        Temario.model_validate(datos)


def test_leccion_demasiado_corta():
    datos = leccion_falsa(1).model_dump()
    for s in datos["secciones"]:
        s["texto"] = "Muy corto."
    with pytest.raises(ValidationError, match="palabras"):
        Leccion.model_validate(datos)


def test_punto_clave_demasiado_largo():
    with pytest.raises(ValidationError, match="90 caracteres"):
        Seccion(titulo="Sección", texto="Texto", puntos_clave=["corto", "x" * 91])


def _pregunta(**cambios):
    datos = {
        "enunciado": "¿Qué haces antes de levantar una caja?",
        "opciones": ["A", "B", "C", "D"],
        "correcta": 1,
        "explicacion": "Porque así lo explica la lección.",
    }
    datos.update(cambios)
    return Pregunta.model_validate(datos)


def test_pregunta_valida():
    assert _pregunta().correcta == 1


@pytest.mark.parametrize(
    "cambios",
    [
        {"opciones": ["A", "B", "C"]},
        {"opciones": ["A", "B", "C", "D", "E"]},
        {"opciones": ["A", "b", "B", "D"]},
        {"correcta": 4},
        {"correcta": -1},
    ],
)
def test_pregunta_invalida(cambios):
    with pytest.raises(ValidationError):
        _pregunta(**cambios)
