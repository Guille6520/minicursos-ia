from math import comb

import pytest

from minicursos.calidad import (
    AVISO_CORTA,
    avisos_curso,
    avisos_pregunta,
    avisos_test,
    correcta_destaca_por_corta,
    correcta_destaca_por_longitud,
    corte_del_patron,
    veces_mas_larga_y_mas_corta,
)
from minicursos.esquemas import Pregunta, TestLeccion


def _pregunta(opciones, correcta):
    return Pregunta(
        enunciado="¿Qué haces ante un derrame?", opciones=opciones, correcta=correcta,
        explicacion="Porque lo dice la lección.",
    )


def test_correcta_mucho_mas_larga_se_marca():
    p = _pregunta(["Nada", "Correr", "Avisar al responsable y señalizar la zona", "Irse"], 2)
    assert correcta_destaca_por_longitud(p)


def test_longitudes_parecidas_no_se_marcan():
    p = _pregunta(["Avisar ya", "Limpiar ya", "Señalizar", "Esperar un"], 0)
    assert not correcta_destaca_por_longitud(p)


def test_avisos_del_test():
    larga = _pregunta(["No", "Sí", "Depende del procedimiento de tu empresa", "Nunca"], 2)
    corta = _pregunta(["Opción A", "Opción B", "Opción C", "Opción D"], 1)
    t = TestLeccion(numero=1, preguntas=[larga, corta, corta, corta, larga])
    avisos = avisos_test(t)
    assert len(avisos) == 2
    assert avisos[0].startswith("Pregunta 1")


def test_correcta_mucho_mas_corta_se_marca():
    p = _pregunta(
        ["Avisar", "Seguir como si nada hubiera pasado", "Limpiarlo tú con lo que haya cerca",
         "Esperar a que lo limpie otra persona"], 0,
    )
    assert correcta_destaca_por_corta(p) and not correcta_destaca_por_longitud(p)
    t = TestLeccion(numero=1, preguntas=[p] * 5)
    assert avisos_pregunta(t, 0) == [AVISO_CORTA]


# Diferencias de una o dos letras: ninguna pregunta suelta llega a avisar
LARGA = _pregunta(["Cuatro letras más", "Cuatro letras", "Cuatro letra", "Cuatro letr"], 0)
MEDIA = _pregunta(["Cuatro letras más", "Cuatro letras", "Cuatro letra", "Cuatro letr"], 1)
CORTA = _pregunta(["Cuatro letras más", "Cuatro letras", "Cuatro letra", "Cuatro letr"], 3)
EMPATE = _pregunta(["Opción A", "Opción B", "Opción C", "Opción D"], 0)


def _curso(preguntas):
    return [
        TestLeccion(numero=n + 1, preguntas=preguntas[n * 5:n * 5 + 5])
        for n in range(len(preguntas) // 5)
    ]


@pytest.mark.parametrize(("pregunta", "cual"), [(LARGA, "larga"), (CORTA, "corta")])
def test_el_patron_se_ve_en_el_conjunto(pregunta, cual):
    assert avisos_curso(_curso([pregunta] * 7 + [MEDIA] * 8)) == []
    avisos = avisos_curso(_curso([pregunta] * 8 + [MEDIA] * 7))
    assert len(avisos) == 1
    assert f"en 8 de 15 preguntas la correcta es la opción más {cual}" in avisos[0]


def test_reparto_normal_y_empates_no_avisan():
    assert avisos_curso(_curso([LARGA] * 4 + [CORTA] * 4 + [MEDIA] * 7)) == []
    assert veces_mas_larga_y_mas_corta(_curso([EMPATE] * 15)) == (0, 0)
    assert avisos_curso([]) == []


def test_el_corte_sale_de_la_binomial():
    def por_azar(k, n):
        return sum(comb(n, i) * 3 ** (n - i) for i in range(k, n + 1)) / 4**n

    for n in (5, 10, 15, 30):
        k = corte_del_patron(n)
        assert por_azar(k, n) < 0.025 <= por_azar(k - 1, n)
    assert corte_del_patron(15) == 8
