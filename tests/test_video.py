import pytest
from PIL import Image

from minicursos.audio import silencio_mp3
from minicursos.diapositivas import diapositivas
from minicursos.esquemas import AudioLeccion, Pista
from minicursos.generacion.curso import cargar_curso, generar_texto_curso
from minicursos.generacion.imagenes import generar_imagenes_curso
from minicursos.generacion.voz import generar_voz_curso
from minicursos.proveedores import curso_falso
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, VozSimulada
from minicursos.video import (
    ALTO,
    ANCHO,
    FfmpegNoEncontrado,
    comprobar_sincronia,
    dibujar_portada,
    dibujar_seccion,
    duraciones_diapositivas,
    montar_video,
    partir_lineas,
    ruta_ffmpeg,
)
from minicursos.video import fuente as cargar_fuente

try:
    ruta_ffmpeg()
    HAY_FFMPEG = True
except FfmpegNoEncontrado:
    HAY_FFMPEG = False

necesita_ffmpeg = pytest.mark.skipif(not HAY_FFMPEG, reason="ffmpeg no está instalado")


def test_partir_lineas_respeta_el_ancho():
    letra = cargar_fuente("normal", 32)
    texto = "Antes de levantar una caja comprueba el peso y despeja el camino hasta el destino"
    lineas = partir_lineas(texto, letra, 400)
    assert len(lineas) > 1
    assert all(letra.getlength(x) <= 400 for x in lineas)
    assert " ".join(lineas) == texto


def test_duraciones_suman_la_narracion():
    audio = AudioLeccion(
        numero=1, proveedor="edge", voz="v", pausa_s=0.6, archivo="a.mp3", duracion_s=0,
        pistas=[Pista(diapositiva=i, archivo=f"{i}.mp3", duracion_s=d)
                for i, d in enumerate([2.0, 10.0, 5.0])],
    )
    assert duraciones_diapositivas(audio) == pytest.approx([2.6, 10.6, 5.0])


def test_diapositivas_tienen_el_tamano_del_video():
    t = curso_falso.temario_falso("Tema de prueba")
    diapos = diapositivas(curso_falso.leccion_falsa(1), t)
    imagen = Image.new("RGB", (1024, 1024), (90, 120, 150))
    assert dibujar_portada(diapos[0], imagen, 1).size == (ANCHO, ALTO)
    assert dibujar_seccion(diapos[1], imagen).size == (ANCHO, ALTO)
    # Sin imagen también se dibuja
    assert dibujar_seccion(diapos[1], None).size == (ANCHO, ALTO)


@necesita_ffmpeg
def test_cada_diapositiva_aparece_cuando_le_toca(tmp_path):
    # Tres colores bien distintos y una narración de 1 + 2 + 1,5 s con pausas de 0,6
    colores = [(220, 30, 30), (30, 200, 30), (30, 30, 220)]
    pngs = []
    for i, c in enumerate(colores):
        ruta = tmp_path / f"{i}.png"
        Image.new("RGB", (ANCHO, ALTO), c).save(ruta)
        pngs.append(ruta)
    pistas = [silencio_mp3(d) for d in (1.0, 2.0, 1.5)]
    audio = tmp_path / "narracion.mp3"
    audio.write_bytes(silencio_mp3(0.6).join(pistas))
    duraciones = [1.6, 2.6, 1.5]

    video = tmp_path / "v.mp4"
    montar_video(pngs, duraciones, audio, video)

    for i, instante, dif in comprobar_sincronia(video, pngs, duraciones):
        assert dif < 10, f"diapositiva {i} en {instante:.2f} s difiere {dif:.1f}"
    # Y justo antes del primer cambio todavía se ve la primera
    _, _, dif = comprobar_sincronia(video, pngs[:1], [0.0], margen_s=1.4)[0]
    assert dif < 10


@necesita_ffmpeg
def test_video_del_curso_simulado(tmp_path, registro):
    from minicursos.video import duracion_video, generar_videos_curso

    carpeta = tmp_path / "curso"
    texto = TextoSimulado(curso_falso.responder)
    curso = generar_texto_curso("Tema de prueba", "operarios", carpeta, registro, texto, texto)
    curso = generar_voz_curso(curso, carpeta, registro, VozSimulada())
    curso = generar_imagenes_curso(curso, carpeta, registro, ImagenSimulada())

    videos = generar_videos_curso(curso, carpeta, registro)
    assert len(videos) == 3
    for audio, ruta in zip(curso.audios, videos, strict=True):
        assert duracion_video(ruta) == pytest.approx(audio.duracion_s, abs=0.2)
    assert cargar_curso(carpeta).videos == ["leccion_1/video_leccion_1.mp4",
                                            "leccion_2/video_leccion_2.mp4",
                                            "leccion_3/video_leccion_3.mp4"]
    medidas = [x for x in registro.leer() if x.operacion == "video"]
    assert len(medidas) == 3 and all(x.coste_usd == 0 for x in medidas)


@necesita_ffmpeg
def test_pista_de_video_dura_lo_mismo_que_el_audio(tmp_path):
    import subprocess

    from minicursos.video import ruta_ffmpeg

    pngs, duraciones = [], [1.2, 2.3, 3.4]
    for i in range(3):
        ruta = tmp_path / f"{i}.png"
        Image.new("RGB", (ANCHO, ALTO), (i * 80, 50, 50)).save(ruta)
        pngs.append(ruta)
    audio = tmp_path / "a.mp3"
    audio.write_bytes(silencio_mp3(sum(duraciones)))
    video = tmp_path / "v.mp4"
    montar_video(pngs, duraciones, audio, video)

    salida = subprocess.run(
        [ruta_ffmpeg("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,duration",
         "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True,
    ).stdout.split()
    duraciones_pistas = {tipo: float(d) for tipo, d in (x.split(",") for x in salida)}
    assert duraciones_pistas["video"] == pytest.approx(duraciones_pistas["audio"], abs=0.1)
