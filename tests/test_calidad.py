from minicursos.calidad import avisos_test, correcta_destaca_por_longitud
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
