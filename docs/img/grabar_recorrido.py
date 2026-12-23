"""Graba docs/img/recorrido.gif: reviso una pieza en la app, la apruebo y veo la lección.

    python -m uv run --with playwright python docs/img/grabar_recorrido.py

Usa el Chrome instalado y una copia temporal del curso de ejemplo, así que los clics de
aprobar no tocan la revisión de verdad. La app arranca sin claves, y del curso quito el
registro de llamadas para que no salgan costes ni tiempos que luego caduquen.
"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

from minicursos.video import fuente, ruta_ffmpeg

RAIZ = Path(__file__).resolve().parents[2]
CURSO = RAIZ / "salida" / "ejemplo-revisado"
WEB = RAIZ / "ejemplos" / "prevencion-riesgos-almacen" / "web" / "leccion_1.html"
SALIDA = Path(__file__).with_name("recorrido.gif")
PUERTO = 8599
ANCHO, ALTO, PIE = 1120, 700, 52
ANCHO_GIF = 900
PENDIENTES = ("leccion_1.texto", "leccion_1.imagen")


class Rollo:
    """Los fotogramas, cada uno con lo que dura."""

    def __init__(self) -> None:
        self.fotogramas: list[tuple[Image.Image, float]] = []
        self.rotulo = ""

    def foto(self, pagina: Page, segundos: float, clic: tuple[float, float] | None = None) -> None:
        imagen = Image.open(io.BytesIO(pagina.screenshot())).convert("RGB")
        lienzo = Image.new("RGB", (ANCHO, ALTO + PIE), (11, 31, 42))
        lienzo.paste(imagen, (0, 0))
        dibujo = ImageDraw.Draw(lienzo)
        dibujo.text((24, ALTO + 10), self.rotulo, font=fuente("negrita", 24), fill="white")
        if clic:
            x, y = clic
            dibujo.ellipse((x - 20, y - 20, x + 20, y + 20), outline=(255, 170, 0), width=6)
        self.fotogramas.append((lienzo, segundos))

    def pulsar(self, pagina: Page, boton) -> None:
        caja = boton.bounding_box()
        centro = (caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2)
        self.foto(pagina, 0.8, centro)
        boton.click()

    def bajar(self, pagina: Page, x: int, pixeles: int, pasos: int = 5) -> None:
        pagina.mouse.move(x, ALTO // 2)
        for _ in range(pasos):
            pagina.mouse.wheel(0, pixeles / pasos)
            pagina.wait_for_timeout(120)
            self.foto(pagina, 0.12)

    def guardar(self, trabajo: Path) -> None:
        lineas = []
        for i, (imagen, segundos) in enumerate(self.fotogramas):
            imagen.save(trabajo / f"{i:03d}.png")
            lineas += [f"file '{i:03d}.png'", f"duration {segundos}"]
        lineas.append(lineas[-2])
        (trabajo / "lista.txt").write_text("\n".join(lineas), encoding="utf-8")
        filtro = (
            f"fps=10,scale={ANCHO_GIF}:-1:flags=lanczos,split[a][b];"
            "[a]palettegen=max_colors=128:stats_mode=full[p];"
            "[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle"
        )
        subprocess.run(
            [ruta_ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-i", "lista.txt",
             "-vf", filtro, str(SALIDA)],
            cwd=trabajo, check=True,
        )


def copiar_curso(salida: Path) -> None:
    carpeta = salida / "prevencion-riesgos-almacen"
    shutil.copytree(CURSO, carpeta, ignore=shutil.ignore_patterns(
        "exportado", "llamadas.jsonl", "informe*.json", "*.html", "*.zip", "*.xml"
    ))
    ruta = carpeta / "revision.json"
    revision = json.loads(ruta.read_text(encoding="utf-8"))
    revision["sesiones"] = []
    for nombre, pieza in revision["piezas"].items():
        pieza["estado"] = "pendiente" if nombre in PENDIENTES else "aprobada"
    ruta.write_text(json.dumps(revision, ensure_ascii=False), encoding="utf-8")


def esperar_a_la_app() -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://localhost:{PUERTO}/_stcore/health", timeout=1)
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("la app no ha arrancado")


def ver_el_test(pagina: Page) -> None:
    pagina.wait_for_timeout(900)  # la página se desplaza sola al corregir
    pagina.evaluate("""scrollTo({behavior: 'instant',
        top: document.querySelector('#test').getBoundingClientRect().top + scrollY - 70})""")
    pagina.wait_for_timeout(300)


def grabar(pagina: Page, rollo: Rollo) -> None:
    pagina.goto(f"http://localhost:{PUERTO}")
    aprobar = pagina.get_by_role("button", name="Aprobar y seguir").first
    aprobar.wait_for(timeout=30_000)
    pagina.wait_for_timeout(1500)
    rollo.rotulo = "1. Reviso el curso pieza a pieza"
    rollo.foto(pagina, 1.8)
    rollo.bajar(pagina, 760, 420)
    rollo.foto(pagina, 1.0)
    pagina.mouse.wheel(0, -2000)
    pagina.wait_for_timeout(400)
    rollo.rotulo = "2. La apruebo y pasa sola a la siguiente"
    rollo.pulsar(pagina, aprobar)
    pagina.wait_for_timeout(2500)
    rollo.foto(pagina, 2.0)

    pagina.goto(WEB.as_uri())
    pagina.wait_for_timeout(800)
    rollo.rotulo = "3. Solo se exporta lo aprobado: la web del curso"
    rollo.foto(pagina, 1.6)
    pagina.evaluate("document.querySelector('video').scrollIntoView({block: 'center'})")
    pagina.evaluate("v = document.querySelector('video'); v.muted = true; v.currentTime = 12")
    pagina.evaluate("v.play()")
    pagina.wait_for_timeout(700)
    for _ in range(4):
        rollo.foto(pagina, 0.5)
        pagina.wait_for_timeout(900)
    pagina.evaluate("v.pause()")
    ver_el_test(pagina)
    rollo.rotulo = "4. Con vídeo, subtítulos y un test que explica cada respuesta"
    rollo.foto(pagina, 1.0)
    correcta = json.loads(pagina.locator("#soluciones").text_content())[0]
    rollo.pulsar(pagina, pagina.locator(".pregunta").first.locator(".opcion").nth(correcta))
    rollo.pulsar(pagina, pagina.locator("#comprobar"))
    ver_el_test(pagina)
    rollo.foto(pagina, 2.6)


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="recorrido-") as tmp:
        trabajo = Path(tmp)
        copiar_curso(trabajo / "salida")
        entorno = os.environ | {
            "CARPETA_SALIDA": str(trabajo / "salida"), "ANTHROPIC_API_KEY": "",
            "CLOUDFLARE_API_TOKEN": "", "CLOUDFLARE_ACCOUNT_ID": "",
        }
        app = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "src/minicursos/app.py",
             "--server.headless", "true", "--server.port", str(PUERTO)],
            cwd=RAIZ, env=entorno, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        rollo = Rollo()
        try:
            esperar_a_la_app()
            with sync_playwright() as p:
                navegador = p.chromium.launch(channel="chrome")
                pagina = navegador.new_page(
                    viewport={"width": ANCHO, "height": ALTO}, color_scheme="light", locale="es-ES"
                )
                grabar(pagina, rollo)
                navegador.close()
        finally:
            app.terminate()
            app.wait()
        rollo.guardar(trabajo)
    segundos = sum(s for _, s in rollo.fotogramas)
    print(f"{SALIDA.name}: {segundos:.0f} s, {SALIDA.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
