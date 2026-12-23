import pytest

from minicursos.esquemas import AudioLeccion, Frase, Pista
from minicursos.proveedores import curso_falso
from minicursos.subtitulos import (
    MAX_CARACTERES,
    frases_leccion,
    inicio_de_cada_seccion,
    webvtt,
)

TEMARIO = curso_falso.temario_falso("Tema de prueba")
LECCION = curso_falso.leccion_falsa(1)


def audio(frases=()) -> AudioLeccion:
    return AudioLeccion(
        numero=1, proveedor="edge", voz="v", pausa_s=0.6, archivo="a.mp3", duracion_s=0,
        pistas=[Pista(diapositiva=0, archivo="0.mp3", duracion_s=2, frases=list(frases))]
        + [Pista(diapositiva=i, archivo=f"{i}.mp3", duracion_s=30) for i in range(1, 5)],
    )


def test_los_subtitulos_dicen_toda_la_leccion_y_en_orden():
    frases = frases_leccion(audio(), LECCION, TEMARIO)
    dicho = " ".join(f.texto for f in frases)
    assert " ".join(LECCION.texto.split()) in dicho
    assert all(len(f.texto) <= MAX_CARACTERES for f in frases)
    assert all(a.fin_s <= b.inicio_s + 1e-6 for a, b in zip(frases, frases[1:], strict=False))
    # Vuelve a cuadrar en cada diapositiva aunque el reparto sea aproximado
    assert any(f.inicio_s == pytest.approx(2.6) for f in frases)


def test_usa_los_tiempos_del_proveedor_si_los_da():
    frases = frases_leccion(
        audio([Frase(texto="Hola.", inicio_s=0.1, fin_s=1.3)]), LECCION, TEMARIO
    )
    assert (frases[0].inicio_s, frases[0].fin_s) == (0.1, 1.3)


def test_webvtt():
    texto = webvtt([Frase(texto="Peso < 25 kg & listo", inicio_s=61.5, fin_s=3661.25)])
    assert texto.startswith("WEBVTT\n\n00:01:01.500 --> 01:01:01.250\n")
    assert "Peso &lt; 25 kg &amp; listo" in texto


def test_los_capitulos_empiezan_donde_su_diapositiva():
    assert inicio_de_cada_seccion(audio()) == {0: 0, 1: 2.6, 2: 33.2, 3: 63.8, 4: 94.4}
