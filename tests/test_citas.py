import pytest

from minicursos.citas import cifras_que_faltan, localizar, matiz_fuera


@pytest.mark.parametrize(
    ("cita", "texto"),
    [
        ("Mantén 2 metros de distancia.", "Mantén  2\nmetros de\u00a0distancia."),
        ("Usa la carretilla.", "Usa la carre-\ntilla."),
        ("Curso teórico-práctico.", "Curso teórico-\npráctico."),
        ('Pulsa "parar" siempre.', "Pulsa «parar» siempre."),
        ("Avisa a la oficina.", "Avisa a la o\ufb01cina."),
        ("«Avisa al encargado.»", "Avisa al encargado."),
        ("Señalización del pasillo.", "Sen\u0303alizacio\u0301n del pasillo.".encode().decode()),
    ],
)
def test_encuentra_la_cita_aunque_cambie_la_maquetacion(cita, texto):
    import unicodedata

    texto = unicodedata.normalize("NFC", texto)
    inicio, fin = localizar(cita, texto)
    assert (inicio, fin) == (0, len(texto))


@pytest.mark.parametrize(
    ("cita", "texto"),
    [
        ("a 3 metros", "Colócate a 2 metros."),
        ("5 metros", "Colócate a 15 metros."),
        ("5 metros", "Colócate a 1,5 metros."),
        ("a 2", "Colócate a 2,5 metros."),
        ("a 2 metros del muelle", "Colócate a 2 metros, lejos del muelle."),
        ("10² kilos", "102 kilos"),
        ("", "Lo que sea"),
    ],
)
def test_no_da_por_buena_una_cita_parecida(cita, texto):
    assert localizar(cita, texto) is None


def test_devuelve_la_posicion_en_el_original():
    texto = "Antes.  No subas a la carre-\ntilla.  Después."
    inicio, fin = localizar("No subas a la carretilla.", texto)
    assert texto[inicio:fin] == "No subas a la carre-\ntilla."


@pytest.mark.parametrize(
    ("norma", "cita", "faltan"),
    [
        ("Máximo 10 km/h", "No superar los 10 km/h", []),
        ("Máximo 12 km/h", "No superar los 10 km/h", ["12"]),
        ("Cada 2 horas", "Cada dos horas", []),
        ("Cada tres horas", "Cada dos horas", ["3"]),
        ("Hasta 1500 kg", "Hasta 1.500 kg", []),
        ("Hasta 2.5 m", "Hasta 2,5 m", []),
        ("Avisa a una persona", "Avisa al encargado", []),
        ("Espera 1 minuto", "Espera un minuto", []),
        ("Cada noventa y cinco minutos", "Cada 95 minutos", []),
        ("Cada 95 minutos", "Cada noventa minutos", ["95"]),
        ("Son veinticinco kilos", "Son 25 kilos", []),
    ],
)
def test_cifras_de_la_norma_en_la_cita(norma, cita, faltan):
    assert cifras_que_faltan(norma, cita) == faltan


@pytest.mark.parametrize(
    ("texto", "cita", "matiz"),
    [
        ("No se puede cruzar el muelle.", "se puede cruzar el muelle.", "No"),
        ("Se puede cruzar salvo en carga.", "Se puede cruzar", "salvo"),
        ("No corras. Se puede cruzar.", "Se puede cruzar.", None),
        ("Se puede cruzar. No corras.", "Se puede cruzar.", None),
    ],
)
def test_avisa_si_la_cita_deja_fuera_lo_que_le_da_la_vuelta(texto, cita, matiz):
    assert matiz_fuera(texto, *localizar(cita, texto)) == matiz
