"""Dibuja el diagrama del flujo que sale en el README, en claro y en oscuro.

Lo dibujo con Pillow en vez de con Mermaid para que se vea igual en cualquier sitio.
Saco dos versiones (flujo.png y flujo-oscuro.png) y el README elige según el tema de GitHub.
Para regenerarlo: python -m uv run python docs/img/dibujar_flujo.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

from minicursos.video import fuente

ESCALA = 2
ANCHO = 900
ALTO = 735
# Los colores oscuros siguen el fondo del tema oscuro de GitHub para que no se note el borde
PALETAS = {
    "claro": {
        "fondo": (255, 255, 255),
        "tinta": (33, 37, 41),
        "gris": (108, 117, 125),
        "caja": (246, 244, 239),
        "borde": (206, 200, 186),
        "ambar": (201, 143, 0),
        "ambar_claro": (255, 243, 214),
    },
    "oscuro": {
        "fondo": (13, 17, 23),
        "tinta": (230, 237, 243),
        "gris": (139, 148, 158),
        "caja": (22, 27, 34),
        "borde": (61, 68, 77),
        "ambar": (227, 179, 65),
        "ambar_claro": (48, 38, 12),
    },
}


def s(v):
    return round(v * ESCALA)


def caja(d, p, x, y, w, h, titulo, detalle, destacada=False):
    relleno = p["ambar_claro"] if destacada else p["caja"]
    borde = p["ambar"] if destacada else p["borde"]
    d.rounded_rectangle(
        [s(x), s(y), s(x + w), s(y + h)], radius=s(10), fill=relleno, outline=borde, width=s(2)
    )
    f1 = fuente("negrita", s(19))
    f2 = fuente("normal", s(15))
    d.text((s(x + w / 2), s(y + h / 2 - 11)), titulo, font=f1, fill=p["tinta"], anchor="mm")
    d.text((s(x + w / 2), s(y + h / 2 + 14)), detalle, font=f2, fill=p["gris"], anchor="mm")


def flecha(d, x1, y1, x2, y2, color):
    d.line([s(x1), s(y1), s(x2), s(y2)], fill=color, width=s(2))
    # Punta de flecha hacia abajo, que es la única dirección que uso
    d.polygon([(s(x2), s(y2)), (s(x2 - 7), s(y2 - 11)), (s(x2 + 7), s(y2 - 11))], fill=color)


def dibujar(destino: Path, tema: str = "claro") -> None:
    p = PALETAS[tema]
    gris, ambar = p["gris"], p["ambar"]
    im = Image.new("RGB", (s(ANCHO), s(ALTO)), p["fondo"])
    d = ImageDraw.Draw(im)
    centro, w, h = 450, 360, 62

    caja(
        d,
        p,
        centro - w / 2,
        20,
        w,
        h,
        "Tema y público",
        "p. ej. riesgos en almacén, para operarios nuevos",
    )
    flecha(d, centro, 82, centro, 112, gris)
    caja(
        d,
        p,
        centro - w / 2,
        112,
        w,
        h,
        "Temario, 3 lecciones y 3 tests",
        "Claude Haiku 5.5 · validado con Pydantic",
    )

    # La voz sale del texto de cada lección y las imágenes, de sus descripciones
    izq, der, wm = 245, 655, 330
    d.line([s(centro), s(174), s(centro), s(190)], fill=gris, width=s(2))
    d.line([s(izq), s(190), s(der), s(190)], fill=gris, width=s(2))
    flecha(d, izq, 190, izq, 214, gris)
    flecha(d, der, 190, der, 214, gris)
    caja(d, p, izq - wm / 2, 214, wm, h, "Voz por diapositiva", "Edge TTS · un MP3 por diapositiva")
    caja(d, p, der - wm / 2, 214, wm, h, "Portada e imágenes", "flux-1-schnell en Cloudflare")
    d.line([s(izq), s(276), s(izq), s(300)], fill=gris, width=s(2))
    d.line([s(der), s(276), s(der), s(300)], fill=gris, width=s(2))
    d.line([s(izq), s(300), s(der), s(300)], fill=gris, width=s(2))
    flecha(d, centro, 300, centro, 324, gris)
    caja(
        d,
        p,
        centro - w / 2,
        324,
        w,
        h,
        "Vídeo por lección",
        "Pillow dibuja, ffmpeg monta con la voz",
    )

    flecha(d, centro, 386, centro, 416, ambar)
    caja(
        d,
        p,
        centro - w / 2,
        416,
        w,
        74,
        "Revisión humana",
        "App en Streamlit: aprobar, editar o regenerar",
        destacada=True,
    )
    f = fuente("normal", s(15))
    d.text(
        (s(centro + w / 2 + 14), s(453)), "nada sale sin aprobar", font=f, fill=ambar, anchor="lm"
    )

    flecha(d, centro, 490, centro, 520, ambar)
    caja(
        d,
        p,
        centro - w / 2,
        520,
        w,
        h,
        "Exportación de lo aprobado",
        "Web estática · Moodle XML · SCORM 1.2",
    )

    # El registro recorre todo el flujo, así que va aparte, abajo
    d.line([s(60), s(622), s(840), s(622)], fill=p["borde"], width=s(1))
    caja(
        d,
        p,
        150,
        642,
        600,
        70,
        "Registro de cada llamada",
        "proveedor, modelo, tokens o caracteres, segundos, euros y errores",
    )

    im.save(destino, optimize=True)


if __name__ == "__main__":
    carpeta = Path(__file__).parent
    dibujar(carpeta / "flujo.png", "claro")
    dibujar(carpeta / "flujo-oscuro.png", "oscuro")
