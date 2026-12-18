"""Vídeo de cada lección: diapositivas dibujadas con Pillow y montadas con ffmpeg.

Sin modelos de vídeo. Cada diapositiva dura lo que su narración (más la pausa que hay
entre pistas en el MP3 completo), así que la imagen cambia justo cuando cambia el tema.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from minicursos.diapositivas import diapositivas
from minicursos.esquemas import AudioLeccion, Curso, Diapositiva
from minicursos.generacion.curso import guardar_curso
from minicursos.registro import Registro

ANCHO, ALTO = 1280, 720
FPS = 25
FONDO = (245, 242, 236)
TINTA = (28, 32, 38)
ACENTO = (232, 168, 0)  # el amarillo de las marcas de suelo del almacén

FUENTES = {
    "normal": [
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "negrita": [
        "C:/Windows/Fonts/segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
}


class FfmpegNoEncontrado(RuntimeError):
    pass


def ruta_ffmpeg(programa: str = "ffmpeg") -> str:
    """Busca ffmpeg o ffprobe: variable FFMPEG_DIR, PATH, y la carpeta donde lo deja winget
    (una ventana abierta antes de instalarlo no ve el PATH nuevo)."""
    carpeta = os.environ.get("FFMPEG_DIR")
    if carpeta and (Path(carpeta) / f"{programa}.exe").exists():
        return str(Path(carpeta) / f"{programa}.exe")
    encontrado = shutil.which(programa)
    if encontrado:
        return encontrado
    paquetes = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
    for candidato in sorted(paquetes.glob(f"Gyan.FFmpeg*/*/bin/{programa}.exe")):
        return str(candidato)
    raise FfmpegNoEncontrado(
        f"No encuentro {programa}. En Windows: winget install Gyan.FFmpeg; "
        "en Linux: sudo apt-get install ffmpeg"
    )


def fuente(tipo: str, tamano: int) -> ImageFont.FreeTypeFont:
    for ruta in FUENTES[tipo]:
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tamano)
    # La fuente que trae Pillow cubre tildes y eñes; es más sosa, pero vale
    return ImageFont.load_default(size=tamano)


def partir_lineas(texto: str, letra: ImageFont.FreeTypeFont, ancho_max: int) -> list[str]:
    lineas: list[str] = []
    actual = ""
    for palabra in texto.split():
        prueba = f"{actual} {palabra}".strip()
        if letra.getlength(prueba) <= ancho_max or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    return lineas


def _escribir_bloque(
    dibujo: ImageDraw.ImageDraw, x: int, y: int, texto: str,
    letra: ImageFont.FreeTypeFont, ancho_max: int, color, interlineado: float = 1.25,
) -> int:
    """Escribe un párrafo con saltos de línea y devuelve la y donde acaba."""
    alto_linea = int(letra.size * interlineado)
    for linea in partir_lineas(texto, letra, ancho_max):
        dibujo.text((x, y), linea, font=letra, fill=color)
        y += alto_linea
    return y


def dibujar_portada(diapo: Diapositiva, imagen: Image.Image | None, numero: int) -> Image.Image:
    """Imagen de fondo oscurecida, número de lección, título y objetivos."""
    if imagen is not None:
        lienzo = ImageOps.fit(imagen.convert("RGB"), (ANCHO, ALTO))
        lienzo = lienzo.filter(ImageFilter.GaussianBlur(2))
        velo = Image.new("RGB", (ANCHO, ALTO), (10, 12, 16))
        lienzo = Image.blend(lienzo, velo, 0.62)
    else:
        lienzo = Image.new("RGB", (ANCHO, ALTO), TINTA)
    dibujo = ImageDraw.Draw(lienzo)

    x, ancho_texto = 90, ANCHO - 180
    dibujo.text((x, 110), f"LECCIÓN {numero}", font=fuente("negrita", 30), fill=ACENTO)
    y = _escribir_bloque(
        dibujo, x, 160, diapo.titulo, fuente("negrita", 64), ancho_texto, (255, 255, 255), 1.15
    )
    y += 30
    dibujo.text((x, y), "En esta lección vas a:", font=fuente("normal", 30), fill=(220, 220, 220))
    y += 55
    for objetivo in diapo.puntos:
        dibujo.rectangle((x, y + 14, x + 12, y + 26), fill=ACENTO)
        y = _escribir_bloque(
            dibujo, x + 32, y, objetivo, fuente("normal", 30), ancho_texto - 32, (240, 240, 240)
        ) + 12
    return lienzo


def dibujar_seccion(diapo: Diapositiva, imagen: Image.Image | None) -> Image.Image:
    """Imagen a la izquierda y título y puntos clave a la derecha."""
    lienzo = Image.new("RGB", (ANCHO, ALTO), FONDO)
    ancho_imagen = 480
    if imagen is not None:
        lienzo.paste(ImageOps.fit(imagen.convert("RGB"), (ancho_imagen, ALTO)), (0, 0))
    else:
        lienzo.paste(Image.new("RGB", (ancho_imagen, ALTO), TINTA), (0, 0))
    dibujo = ImageDraw.Draw(lienzo)
    dibujo.rectangle((ancho_imagen, 0, ancho_imagen + 10, ALTO), fill=ACENTO)

    x = ancho_imagen + 70
    ancho_texto = ANCHO - x - 70
    y = _escribir_bloque(
        dibujo, x, 90, diapo.titulo, fuente("negrita", 46), ancho_texto, TINTA, 1.15
    )
    y += 40
    letra = fuente("normal", 32)
    for punto in diapo.puntos:
        dibujo.ellipse((x, y + 13, x + 14, y + 27), fill=ACENTO)
        y = _escribir_bloque(dibujo, x + 34, y, punto, letra, ancho_texto - 34, TINTA) + 26
    return lienzo


def duraciones_diapositivas(audio: AudioLeccion) -> list[float]:
    """Cada diapositiva dura su pista más la pausa que la sigue; la última, solo su pista.
    Así la suma coincide con la narración completa."""
    ultima = len(audio.pistas) - 1
    return [
        p.duracion_s + (audio.pausa_s if i < ultima else 0.0)
        for i, p in enumerate(audio.pistas)
    ]


def montar_video(pngs: list[Path], duraciones: list[float], audio: Path, salida: Path) -> None:
    """Concatena las imágenes con su duración y les pone la narración."""
    lista = salida.with_suffix(".txt")
    lineas = []
    for png, duracion in zip(pngs, duraciones, strict=True):
        lineas += [f"file '{png.resolve().as_posix()}'", f"duration {duracion:.3f}"]
    # El demuxer concat no respeta del todo la duración de la última imagen: según el
    # caso el vídeo se queda corto (3 s en una lección real) o, si se repite la última
    # imagen como dicen muchas guías, se alarga lo que dura esa diapositiva. Lo resuelvo
    # sin depender de eso: alargo la última imagen con tpad y corto con -t a la duración
    # exacta de la narración.
    lista.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    orden = [
        ruta_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(lista),
        "-i", str(audio),
        "-c:v", "libx264", "-tune", "stillimage", "-preset", "medium", "-crf", "23",
        "-vf", "tpad=stop_mode=clone:stop_duration=10",
        "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k",
        "-t", f"{sum(duraciones):.3f}", "-movflags", "+faststart",
        str(salida),
    ]
    resultado = subprocess.run(orden, capture_output=True, text=True)
    lista.unlink(missing_ok=True)
    if resultado.returncode != 0:
        raise RuntimeError(f"ffmpeg falló: {resultado.stderr[-1500:]}")


def duracion_video(ruta: Path) -> float:
    salida = subprocess.run(
        [ruta_ffmpeg("ffprobe"), "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(ruta)],
        capture_output=True, text=True, check=True,
    )
    return float(salida.stdout.strip())


def generar_video_leccion(curso: Curso, numero: int, carpeta: Path, registro: Registro) -> Path:
    leccion = next(x for x in curso.lecciones if x.numero == numero)
    audio = next((a for a in curso.audios if a.numero == numero), None)
    if audio is None:
        raise ValueError(f"La lección {numero} no tiene narración: ejecuta antes la orden voz")
    info_imagen = curso.imagen(f"leccion_{numero}")
    imagen = Image.open(carpeta / info_imagen.archivo) if info_imagen else None

    destino = carpeta / f"leccion_{numero}" / "diapositivas"
    destino.mkdir(parents=True, exist_ok=True)
    salida = carpeta / f"leccion_{numero}" / f"video_leccion_{numero}.mp4"

    # El montaje no es una llamada a un modelo, pero lo apunto igual para que el
    # informe enseñe cuánto tarda cada pieza del curso, también las locales
    with registro.medir(f"leccion_{numero}.video", "video", "local", "ffmpeg"):
        pngs = []
        for diapo in diapositivas(leccion, curso.temario):
            if diapo.indice == 0:
                lienzo = dibujar_portada(diapo, imagen, numero)
            else:
                lienzo = dibujar_seccion(diapo, imagen)
            ruta = destino / f"diapo_{diapo.indice:02d}.png"
            lienzo.save(ruta)
            pngs.append(ruta)
        montar_video(pngs, duraciones_diapositivas(audio), carpeta / audio.archivo, salida)
    return salida


def generar_videos_curso(curso: Curso, carpeta: Path, registro: Registro) -> list[Path]:
    videos = [generar_video_leccion(curso, x.numero, carpeta, registro) for x in curso.lecciones]
    curso.videos = [v.relative_to(carpeta).as_posix() for v in videos]
    guardar_curso(curso, carpeta)
    return videos



def fotograma(video: Path, segundo: float) -> Image.Image:
    """Saca el fotograma de un instante. Lo uso para comprobar la sincronía."""
    salida = subprocess.run(
        [ruta_ffmpeg(), "-v", "error", "-ss", f"{segundo:.3f}", "-i", str(video),
         "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, check=True,
    )
    import io

    return Image.open(io.BytesIO(salida.stdout)).convert("RGB")


def diferencia(a: Image.Image, b: Image.Image) -> float:
    """Diferencia media por píxel entre dos imágenes (0 = iguales, 255 = opuestas)."""
    a = a.convert("L").resize((160, 90))
    b = b.convert("L").resize((160, 90))
    datos_a, datos_b = a.tobytes(), b.tobytes()
    return sum(abs(x - y) for x, y in zip(datos_a, datos_b, strict=True)) / len(datos_a)


def comprobar_sincronia(
    video: Path, pngs: list[Path], duraciones: list[float], margen_s: float = 0.3
) -> list[tuple[int, float, float]]:
    """Para cada diapositiva, mira el vídeo un poco después de que empiece y devuelve
    (índice, instante, diferencia con el PNG que debería verse). Con la compresión,
    una diapositiva correcta da diferencias de 1-3 y una equivocada, decenas."""
    resultados = []
    inicio = 0.0
    for i, (png, duracion) in enumerate(zip(pngs, duraciones, strict=True)):
        instante = inicio + margen_s
        resultados.append((i, instante, diferencia(fotograma(video, instante), Image.open(png))))
        inicio += duracion
    return resultados
