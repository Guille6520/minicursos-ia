import io
import subprocess

import pytest
from PIL import Image

from minicursos.audio import silencio_mp3
from minicursos.diapositivas import diapositivas
from minicursos.esquemas import AudioLeccion, Diapositiva, Pista
from minicursos.generacion.curso import cargar_curso, generar_texto_curso
from minicursos.generacion.imagenes import generar_imagenes_curso
from minicursos.generacion.voz import generar_voz_curso
from minicursos.proveedores import curso_falso
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, VozSimulada
from minicursos.video import (
    ALTO,
    ANCHO,
    Capas,
    FfmpegNoEncontrado,
    capas_diapositiva,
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


def fotograma(video, segundo: float) -> Image.Image:
    salida = subprocess.run(
        [ruta_ffmpeg(), "-v", "error", "-ss", f"{segundo:.3f}", "-i", str(video),
         "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, check=True,
    ).stdout
    return Image.open(io.BytesIO(salida)).convert("RGB")


def lisa(color, puntos=()) -> Capas:
    return Capas(
        fondo=Image.new("RGB", (ANCHO, ALTO), color),
        fijo=Image.new("RGBA", (ANCHO, ALTO), (0, 0, 0, 0)), puntos=list(puntos),
    )


def test_diapositivas_tienen_el_tamano_del_video():
    t = curso_falso.temario_falso("Tema de prueba")
    diapos = diapositivas(curso_falso.leccion_falsa(1), t)
    imagen = Image.new("RGB", (1024, 1024), (90, 120, 150))
    for diapo, im in [(diapos[0], imagen), (diapos[1], imagen), (diapos[1], None)]:
        assert capas_diapositiva(diapo, im, 1, 5).completa().size == (ANCHO, ALTO)


def test_los_textos_largos_caben_en_la_diapositiva():
    diapo = Diapositiva(
        indice=1, titulo="Un título de sección bastante largo que ocupa varias líneas enteras",
        puntos=["Un punto clave que apura los noventa caracteres que admite el esquema"] * 4,
        narracion="",
    )
    capas = capas_diapositiva(diapo, None, 1, 5)
    ultimo, _, y = capas.puntos[-1]
    assert y + ultimo.height <= ALTO


def test_ffmpeg_dir_sirve_tambien_en_linux(tmp_path, monkeypatch):
    (tmp_path / "ffmpeg").write_text("", encoding="utf-8")
    monkeypatch.setenv("FFMPEG_DIR", str(tmp_path))
    assert ruta_ffmpeg() == str(tmp_path / "ffmpeg")


def test_no_se_ejecuta_un_ffmpeg_de_la_carpeta_actual(tmp_path, monkeypatch):
    falso = tmp_path / "ffmpeg.exe"
    falso.write_text("", encoding="utf-8")
    monkeypatch.delenv("FFMPEG_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "nada"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("minicursos.video.shutil.which", lambda _: str(falso))
    with pytest.raises(FfmpegNoEncontrado):
        ruta_ffmpeg()


@necesita_ffmpeg
def test_cada_diapositiva_y_cada_punto_aparecen_cuando_toca(tmp_path):
    # Una carpeta con apóstrofo, que antes rompía el montaje
    carpeta = tmp_path / "O'Brien"
    carpeta.mkdir()
    blanco = Image.new("RGBA", (200, 200), (255, 255, 255, 255))
    diapos = [lisa((220, 30, 30)), lisa((30, 200, 30), [(blanco, 100, 100)]), lisa((30, 30, 220))]
    duraciones = [1.6, 2.6, 1.5]
    audio = carpeta / "a.mp3"
    audio.write_bytes(silencio_mp3(sum(duraciones)))
    video = carpeta / "v.mp4"
    montar_video(diapos, duraciones, audio, video)

    def color(segundo, punto=(1000, 600)):
        return fotograma(video, segundo).getpixel(punto)

    assert max(range(3), key=color(1.4).__getitem__) == 0
    assert max(range(3), key=color(1.8).__getitem__) == 1
    assert max(range(3), key=color(4.4).__getitem__) == 2
    # El punto de la segunda diapositiva entra a los 0,6 s, no antes
    assert min(color(1.8, (200, 200))) < 100
    assert min(color(3.4, (200, 200))) > 200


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
    duraciones = [1.2, 2.3, 3.4]
    diapos = [lisa((i * 80, 50, 50)) for i in range(3)]
    audio = tmp_path / "a.mp3"
    audio.write_bytes(silencio_mp3(sum(duraciones)))
    video = tmp_path / "v.mp4"
    montar_video(diapos, duraciones, audio, video)

    salida = subprocess.run(
        [ruta_ffmpeg("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,duration",
         "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True,
    ).stdout.split()
    duraciones_pistas = {tipo: float(d) for tipo, d in (x.split(",") for x in salida)}
    assert duraciones_pistas["video"] == pytest.approx(duraciones_pistas["audio"], abs=0.1)
