"""Vídeo de cada lección: imagen con movimiento, texto que va apareciendo y la narración.

Sin modelos de vídeo. Pillow dibuja las capas (velo, título y cada punto clave) y ffmpeg
las monta: la imagen se acerca o se aleja despacio y los puntos entran mientras se habla de
ellos. Cada diapositiva dura lo que su narración más la pausa que hay entre pistas, así que
la imagen cambia justo cuando cambia el tema.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from minicursos.archivos import dentro_del_curso
from minicursos.diapositivas import diapositivas
from minicursos.esquemas import AudioLeccion, Curso, Diapositiva
from minicursos.generacion.curso import guardar_curso
from minicursos.registro import Registro

ANCHO, ALTO = 1280, 720
FPS = 25
TINTA = (11, 31, 42)
BLANCO = (255, 255, 255)
ACENTO = (255, 200, 60)

# La imagen se prepara al doble de tamaño: zoompan redondea a píxeles enteros y con la
# imagen justa el movimiento tiembla
ESCALA_MOVIMIENTO = 2
ZOOM = 0.10
FUNDIDO_S = 0.4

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
    for nombre in (f"{programa}.exe", programa):
        if carpeta and (Path(carpeta) / nombre).is_file():
            return str(Path(carpeta) / nombre)
    encontrado = shutil.which(programa)
    # En Windows, which mira antes en la carpeta actual que en el PATH. No quiero ejecutar
    # un ffmpeg.exe que venga dentro de una carpeta cualquiera
    if encontrado and Path(encontrado).resolve().parent != Path.cwd():
        return str(Path(encontrado).resolve())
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


@dataclass
class Capas:
    """Una diapositiva separada en lo que se mueve, lo que está fijo y lo que va entrando."""

    fondo: Image.Image
    fijo: Image.Image
    puntos: list[tuple[Image.Image, int, int]]

    def completa(self) -> Image.Image:
        """Cómo se ve al final, con todos los puntos."""
        lienzo = self.fondo.resize((ANCHO, ALTO), Image.Resampling.LANCZOS).convert("RGBA")
        lienzo.alpha_composite(self.fijo)
        for imagen, x, y in self.puntos:
            lienzo.alpha_composite(imagen, (x, y))
        return lienzo.convert("RGB")


def _fondo(imagen: Image.Image | None) -> Image.Image:
    tamano = (ANCHO * ESCALA_MOVIMIENTO, ALTO * ESCALA_MOVIMIENTO)
    if imagen is None:
        return Image.new("RGB", tamano, TINTA)
    return ImageOps.fit(imagen.convert("RGB"), tamano, Image.Resampling.LANCZOS)


def _velo(ancho_lleno: int, ancho_total: int, opacidad: int) -> Image.Image:
    """Banda oscura a la izquierda que se deshace hacia la derecha. El texto va sobre la
    parte llena, así que se lee igual con una imagen clara que con una oscura."""
    fila = Image.new("L", (ANCHO, 1))
    fila.putdata([
        opacidad if x <= ancho_lleno
        else max(0, round(opacidad * (1 - (x - ancho_lleno) / (ancho_total - ancho_lleno))))
        for x in range(ANCHO)
    ])
    velo = Image.new("RGBA", (ANCHO, ALTO), (*TINTA, 255))
    velo.putalpha(fila.resize((ANCHO, ALTO)))
    return velo


def _punto(texto: str, letra: ImageFont.FreeTypeFont, ancho_max: int) -> Image.Image:
    alto_linea = int(letra.size * 1.25)
    lineas = partir_lineas(texto, letra, ancho_max - 40)
    imagen = Image.new("RGBA", (ancho_max, alto_linea * len(lineas) + 8), (*TINTA, 0))
    dibujo = ImageDraw.Draw(imagen)
    centro = int(letra.size * 0.66)
    dibujo.rectangle((0, centro - 8, 16, centro + 8), fill=ACENTO)
    _escribir_bloque(dibujo, 40, 0, texto, letra, ancho_max - 40, BLANCO)
    return imagen


def capas_diapositiva(
    diapo: Diapositiva, imagen: Image.Image | None, numero: int, total: int
) -> Capas:
    portada = diapo.indice == 0
    x, ancho_texto = 80, 900 if portada else 660
    fijo = _velo(980 if portada else 740, 1280 if portada else 1040, 226)
    dibujo = ImageDraw.Draw(fijo)
    etiqueta = f"LECCIÓN {numero}" if portada else f"{diapo.indice} / {total - 1}"

    # Con títulos o puntos largos, la letra baja un escalón hasta que cabe todo
    for escala in (1.0, 0.9, 0.8, 0.7):
        titulo = fuente("negrita", int((66 if portada else 54) * escala))
        normal = fuente("normal", int(38 * escala))
        puntos = [_punto(p, normal, ancho_texto) for p in diapo.puntos]
        alto_titulo = len(partir_lineas(diapo.titulo, titulo, ancho_texto)) * int(
            titulo.size * 1.12
        )
        alto = 50 + alto_titulo + 34 + sum(p.height + 14 for p in puntos)
        if alto <= ALTO - 110:
            break

    y = max(50, (ALTO - alto) // 2)
    dibujo.text((x, y), etiqueta, font=fuente("negrita", 28), fill=ACENTO)
    y = _escribir_bloque(dibujo, x, y + 50, diapo.titulo, titulo, ancho_texto, BLANCO, 1.12) + 34
    colocados = []
    for punto in puntos:
        colocados.append((punto, x, y))
        y += punto.height + 14
    return Capas(fondo=_fondo(imagen), fijo=fijo, puntos=colocados)


def duraciones_diapositivas(audio: AudioLeccion) -> list[float]:
    """Cada diapositiva dura su pista más la pausa que la sigue; la última, solo su pista.
    Así la suma coincide con la narración completa."""
    ultima = len(audio.pistas) - 1
    return [
        p.duracion_s + (audio.pausa_s if i < ultima else 0.0)
        for i, p in enumerate(audio.pistas)
    ]


def _ejecutar(orden: list[str]) -> None:
    resultado = subprocess.run(orden, capture_output=True, text=True, errors="replace")
    if resultado.returncode != 0:
        raise RuntimeError(f"ffmpeg falló: {resultado.stderr[-1500:]}")


def entrada_de_puntos(cuantos: int, duracion: float) -> list[float]:
    """Segundo en que aparece cada punto: repartidos por los tres primeros cuartos."""
    return [min(0.6, duracion / 4) + i * duracion * 0.75 / cuantos for i in range(cuantos)]


def montar_segmento(
    capas: Capas, fotogramas: int, acercar: bool, trabajo: Path, salida: Path
) -> None:
    duracion = fotogramas / FPS
    capas.fondo.save(trabajo / "fondo.jpg", quality=92)
    capas.fijo.save(trabajo / "fijo.png")
    entradas = ["-i", str(trabajo / "fondo.jpg")]
    capas_fijas = [("fijo.png", 0, 0, 0.0)]
    tiempos = entrada_de_puntos(len(capas.puntos), duracion)
    for i, ((imagen, x, y), t) in enumerate(zip(capas.puntos, tiempos, strict=True)):
        imagen.save(trabajo / f"punto_{i}.png")
        capas_fijas.append((f"punto_{i}.png", x, y, t))
    for nombre, *_ in capas_fijas:
        entradas += ["-framerate", str(FPS), "-i", str(trabajo / nombre)]

    avance = f"on/{max(fotogramas - 1, 1)}"
    zoom = f"1+{ZOOM}*{avance}" if acercar else f"{1 + ZOOM}-{ZOOM}*{avance}"
    filtros = [
        f"[0:v]zoompan=z='{zoom}':x='(iw-iw/zoom)*0.7':y='(ih-ih/zoom)/2':d={fotogramas}"
        f":s={ANCHO}x{ALTO}:fps={FPS}[v0]"
    ]
    for i, (_, x, y, t) in enumerate(capas_fijas):
        # Se lee una vez y se repite ya convertida; con -loop 1, ffmpeg descomprimía el PNG
        # en cada fotograma
        entrada = f"[{i + 1}:v]format=yuva420p,loop={fotogramas}:1,setpts=N/{FPS}/TB"
        if i:
            entrada += f",fade=t=in:st={t:.3f}:d={FUNDIDO_S}:alpha=1"
        filtros += [f"{entrada}[c{i}]", f"[v{i}][c{i}]overlay={x}:{y}[v{i + 1}]"]
    _ejecutar([
        ruta_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", *entradas,
        "-filter_complex", ";".join(filtros), "-map", f"[v{len(capas_fijas)}]",
        "-frames:v", str(fotogramas), "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
        str(salida),
    ])


def montar_video(
    diapos: list[Capas], duraciones: list[float], audio: Path, salida: Path
) -> None:
    """Un trozo de vídeo por diapositiva, unidos sin recomprimir y con la narración."""
    with tempfile.TemporaryDirectory(prefix="minicursos-") as tmp:
        trabajo = Path(tmp)
        lineas, acumulado, hechos = [], 0.0, 0
        for i, (capas, duracion) in enumerate(zip(diapos, duraciones, strict=True)):
            # Redondeo sobre el total y no trozo a trozo, para que el error no se acumule
            acumulado += duracion
            fotogramas = max(1, round(acumulado * FPS) - hechos)
            hechos += fotogramas
            montar_segmento(capas, fotogramas, i % 2 == 0, trabajo, trabajo / f"{i:02d}.mp4")
            # Rutas relativas a la lista: así da igual qué caracteres tenga la carpeta
            lineas.append(f"file '{i:02d}.mp4'")
        (trabajo / "lista.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
        final = trabajo / "final.mp4"
        _ejecutar([
            ruta_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-i", str(trabajo / "lista.txt"), "-i", str(audio),
            "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "96k",
            "-t", f"{sum(duraciones):.3f}", "-movflags", "+faststart", str(final),
        ])
        # Si algo falla antes, el vídeo anterior sigue entero en su sitio
        shutil.move(str(final), str(salida))


def duracion_video(ruta: Path) -> float:
    salida = subprocess.run(
        [ruta_ffmpeg("ffprobe"), "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(ruta)],
        capture_output=True, text=True, check=True,
    )
    return float(salida.stdout.strip())


def _imagen_de(curso: Curso, carpeta: Path, numero: int, seccion: int) -> Image.Image | None:
    """La de la sección si la tiene y, si no, la de la lección."""
    base = f"leccion_{numero}"
    info = (curso.imagen(f"{base}_seccion_{seccion}") if seccion else None) or curso.imagen(base)
    return Image.open(dentro_del_curso(carpeta, info.archivo)) if info else None


def generar_video_leccion(curso: Curso, numero: int, carpeta: Path, registro: Registro) -> Path:
    leccion = next(x for x in curso.lecciones if x.numero == numero)
    audio = next((a for a in curso.audios if a.numero == numero), None)
    if audio is None:
        raise ValueError(f"La lección {numero} no tiene narración: ejecuta antes la orden voz")
    destino = carpeta / f"leccion_{numero}" / "diapositivas"
    destino.mkdir(parents=True, exist_ok=True)
    salida = carpeta / f"leccion_{numero}" / f"video_leccion_{numero}.mp4"

    # El montaje no es una llamada a un modelo, pero lo apunto igual para que el
    # informe enseñe cuánto tarda cada pieza del curso, también las locales
    with registro.medir(f"leccion_{numero}.video", "video", "local", "ffmpeg"):
        lista = diapositivas(leccion, curso.temario)
        capas = [
            capas_diapositiva(d, _imagen_de(curso, carpeta, numero, d.indice), numero, len(lista))
            for d in lista
        ]
        for viejo in destino.glob("diapo_*.png"):
            viejo.unlink()
        for d, c in zip(lista, capas, strict=True):
            c.completa().save(destino / f"diapo_{d.indice:02d}.png")
        montar_video(
            capas, duraciones_diapositivas(audio), dentro_del_curso(carpeta, audio.archivo), salida
        )
    return salida


def generar_videos_curso(curso: Curso, carpeta: Path, registro: Registro) -> list[Path]:
    videos = [generar_video_leccion(curso, x.numero, carpeta, registro) for x in curso.lecciones]
    curso.videos = [v.relative_to(carpeta).as_posix() for v in videos]
    guardar_curso(curso, carpeta)
    return videos
