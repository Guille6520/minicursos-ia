"""Dibuja el diagrama del flujo que sale en el README (docs/img/flujo.png).

Lo dibujo con Pillow en vez de con Mermaid para que se vea igual en cualquier sitio.
Para regenerarlo: python -m uv run python docs/img/dibujar_flujo.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

from minicursos.video import fuente

ESCALA = 2
ANCHO = 900
ALTO = 735
FONDO = (255, 255, 255)
TINTA = (33, 37, 41)
GRIS = (108, 117, 125)
CAJA = (246, 244, 239)
BORDE = (206, 200, 186)
AMBAR = (201, 143, 0)
AMBAR_CLARO = (255, 243, 214)


def s(v):
    return round(v * ESCALA)


def caja(d, x, y, w, h, titulo, detalle, relleno=CAJA, borde=BORDE):
    d.rounded_rectangle(
        [s(x), s(y), s(x + w), s(y + h)], radius=s(10), fill=relleno, outline=borde, width=s(2)
    )
    f1 = fuente("negrita", s(19))
    f2 = fuente("normal", s(15))
    d.text((s(x + w / 2), s(y + h / 2 - 11)), titulo, font=f1, fill=TINTA, anchor="mm")
    d.text((s(x + w / 2), s(y + h / 2 + 14)), detalle, font=f2, fill=GRIS, anchor="mm")


def flecha(d, x1, y1, x2, y2, color=GRIS):
    d.line([s(x1), s(y1), s(x2), s(y2)], fill=color, width=s(2))
    # Punta de flecha hacia abajo, que es la única dirección que uso
    d.polygon([(s(x2), s(y2)), (s(x2 - 7), s(y2 - 11)), (s(x2 + 7), s(y2 - 11))], fill=color)


def dibujar(destino: Path) -> None:
    im = Image.new("RGB", (s(ANCHO), s(ALTO)), FONDO)
    d = ImageDraw.Draw(im)
    centro, w, h = 450, 360, 62

    caja(
        d,
        centro - w / 2,
        20,
        w,
        h,
        "Tema y público",
        "p. ej. riesgos en almacén, para operarios nuevos",
    )
    flecha(d, centro, 82, centro, 112)
    caja(
        d,
        centro - w / 2,
        112,
        w,
        h,
        "Temario, 3 lecciones y 3 tests",
        "Claude Haiku 5.5 · validado con Pydantic",
    )

    # La voz sale del texto de cada lección y las imágenes, de sus descripciones
    izq, der, wm = 245, 655, 330
    d.line([s(centro), s(174), s(centro), s(190)], fill=GRIS, width=s(2))
    d.line([s(izq), s(190), s(der), s(190)], fill=GRIS, width=s(2))
    flecha(d, izq, 190, izq, 214)
    flecha(d, der, 190, der, 214)
    caja(d, izq - wm / 2, 214, wm, h, "Voz por diapositiva", "Edge TTS · un MP3 por diapositiva")
    caja(d, der - wm / 2, 214, wm, h, "Portada e imágenes", "flux-1-schnell en Cloudflare")
    d.line([s(izq), s(276), s(izq), s(300)], fill=GRIS, width=s(2))
    d.line([s(der), s(276), s(der), s(300)], fill=GRIS, width=s(2))
    d.line([s(izq), s(300), s(der), s(300)], fill=GRIS, width=s(2))
    flecha(d, centro, 300, centro, 324)
    caja(
        d, centro - w / 2, 324, w, h, "Vídeo por lección", "Pillow dibuja, ffmpeg monta con la voz"
    )

    flecha(d, centro, 386, centro, 416, AMBAR)
    caja(
        d,
        centro - w / 2,
        416,
        w,
        74,
        "Revisión humana",
        "App en Streamlit: aprobar, editar o regenerar",
        AMBAR_CLARO,
        AMBAR,
    )
    f = fuente("normal", s(15))
    d.text(
        (s(centro + w / 2 + 14), s(453)), "nada sale sin aprobar", font=f, fill=AMBAR, anchor="lm"
    )

    flecha(d, centro, 490, centro, 520, AMBAR)
    caja(
        d,
        centro - w / 2,
        520,
        w,
        h,
        "Exportación de lo aprobado",
        "Web estática · Moodle XML · SCORM 1.2",
    )

    # El registro recorre todo el flujo, así que va aparte, abajo
    d.line([s(60), s(622), s(840), s(622)], fill=BORDE, width=s(1))
    caja(
        d,
        150,
        642,
        600,
        70,
        "Registro de cada llamada",
        "proveedor, modelo, tokens o caracteres, segundos, euros y errores",
    )

    im.save(destino, optimize=True)


if __name__ == "__main__":
    dibujar(Path(__file__).with_name("flujo.png"))
