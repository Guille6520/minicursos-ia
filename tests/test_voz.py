import pytest

from minicursos.audio import (
    SEGUNDOS_TRAMA,
    duracion_mp3,
    es_formato_esperado,
    silencio_mp3,
    unir_mp3,
)
from minicursos.diapositivas import diapositivas
from minicursos.generacion.curso import cargar_curso, generar_texto_curso
from minicursos.generacion.voz import PAUSA_S, FormatoInesperado, generar_voz_curso
from minicursos.precios import Uso
from minicursos.proveedores import curso_falso
from minicursos.proveedores.base import RespuestaVoz
from minicursos.proveedores.cloudflare import CloudflareVoz, ErrorCloudflare
from minicursos.proveedores.simulado import TextoSimulado, VozSimulada


def test_silencio_dura_lo_pedido():
    assert duracion_mp3(silencio_mp3(1.0)) == pytest.approx(1.0, abs=SEGUNDOS_TRAMA)
    assert es_formato_esperado(silencio_mp3(0.1))


def test_unir_suma_duraciones_y_pausas():
    a, b = silencio_mp3(1.0), silencio_mp3(2.0)
    unido = unir_mp3([a, b], pausa_s=0.5)
    esperado = duracion_mp3(a) + duracion_mp3(b) + 0.5
    assert duracion_mp3(unido) == pytest.approx(esperado, abs=SEGUNDOS_TRAMA)


def test_diapositivas_portada_mas_secciones():
    t = curso_falso.temario_falso("Tema de prueba")
    leccion = curso_falso.leccion_falsa(2)
    diapos = diapositivas(leccion, t)
    assert len(diapos) == 1 + len(leccion.secciones)
    assert diapos[0].narracion == "Lección 2. Lección de prueba 2."
    assert diapos[0].puntos == t.lecciones[1].objetivos
    assert diapos[1].narracion == leccion.secciones[0].texto


@pytest.fixture
def curso_con_texto(tmp_path, registro):
    carpeta = tmp_path / "curso"
    texto = TextoSimulado(curso_falso.responder)
    generar_texto_curso("Tema de prueba", "operarios", carpeta, registro, texto, texto)
    return carpeta


def test_voz_del_curso_simulado(curso_con_texto, registro):
    carpeta = curso_con_texto
    curso = generar_voz_curso(cargar_curso(carpeta), carpeta, registro, VozSimulada())

    assert [a.numero for a in curso.audios] == [1, 2, 3]
    audio = curso.audios[0]
    assert len(audio.pistas) == 5  # portada + 4 secciones
    for pista in audio.pistas:
        assert (carpeta / pista.archivo).exists()
    assert (carpeta / audio.archivo).exists()

    # La narración completa dura lo que las pistas más las pausas entre ellas
    suma = sum(p.duracion_s for p in audio.pistas) + PAUSA_S * (len(audio.pistas) - 1)
    assert audio.duracion_s == pytest.approx(suma, abs=0.1)

    # Una llamada por diapositiva, apuntada con sus caracteres
    voces = [x for x in registro.leer() if x.operacion == "voz"]
    assert len(voces) == 15
    assert all(x.caracteres > 0 for x in voces)

    # Queda guardado en curso.json
    assert cargar_curso(carpeta).audios == curso.audios


def test_formato_desconocido_se_rechaza(curso_con_texto, registro):
    class VozWav(VozSimulada):
        def generar_voz(self, texto):
            return RespuestaVoz(datos=b"RIFF0000WAVE", extension="wav", uso=Uso(caracteres=1))

    with pytest.raises(FormatoInesperado):
        generar_voz_curso(cargar_curso(curso_con_texto), curso_con_texto, registro, VozWav())


class ClienteFalso:
    def __init__(self, tipo="audio/mpeg", datos=b"\xff\xf3\x64\xc4"):
        self.peticiones = []
        self.tipo, self.datos = tipo, datos

    def ejecutar(self, modelo, cuerpo):
        self.peticiones.append((modelo, cuerpo))
        return self.tipo, self.datos


def test_cloudflare_voz_pide_mp3_en_castellano():
    cliente = ClienteFalso()
    r = CloudflareVoz(cliente, voz="diana").generar_voz("Hola")
    modelo, cuerpo = cliente.peticiones[0]
    assert modelo == "@cf/deepgram/aura-2-es"
    assert cuerpo == {"text": "Hola", "speaker": "diana", "encoding": "mp3"}
    assert r.uso.caracteres == 4


def test_cloudflare_voz_rechaza_respuesta_que_no_es_audio():
    cliente = ClienteFalso(tipo="application/json", datos=b'{"success": false}')
    with pytest.raises(ErrorCloudflare):
        CloudflareVoz(cliente).generar_voz("Hola")


def test_cliente_cloudflare_exige_credenciales():
    from minicursos.proveedores.cloudflare import ClienteCloudflare

    with pytest.raises(ErrorCloudflare, match="CLOUDFLARE"):
        ClienteCloudflare("", "")


def test_edge_sin_red(monkeypatch):
    from minicursos.proveedores import edge

    class ComunicacionFalsa:
        def __init__(self, texto, voz, rate):
            self.voz = voz

        def stream_sync(self):
            yield {"type": "WordBoundary"}
            yield {"type": "audio", "data": b"\xff\xf3"}
            yield {"type": "audio", "data": b"\x64\xc4"}

    monkeypatch.setattr(edge.edge_tts, "Communicate", ComunicacionFalsa)
    r = edge.EdgeVoz("es-ES-ElviraNeural").generar_voz("Hola")
    assert r.datos == b"\xff\xf3\x64\xc4"
    assert r.uso.caracteres == 4


def test_edge_sin_audio_falla(monkeypatch):
    from minicursos.proveedores import edge

    class Vacia:
        def __init__(self, *a, **k):
            pass

        def stream_sync(self):
            return iter([])

    monkeypatch.setattr(edge.edge_tts, "Communicate", Vacia)
    with pytest.raises(edge.SinAudio):
        edge.EdgeVoz().generar_voz("Hola")


def test_audio_cortado_se_detecta(curso_con_texto, registro):
    from minicursos.generacion.voz import AudioCortado

    class VozCortada(VozSimulada):
        def generar_voz(self, texto):
            # Medio segundo de audio para una sección entera
            return RespuestaVoz(datos=silencio_mp3(0.5), extension="mp3",
                                uso=Uso(caracteres=len(texto)))

    with pytest.raises(AudioCortado):
        generar_voz_curso(cargar_curso(curso_con_texto), curso_con_texto, registro, VozCortada())
