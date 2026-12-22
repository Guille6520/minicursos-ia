"""Línea de comandos.

    uv run minicursos generar --tema "..." --publico "..."   # genera el texto del curso
    uv run minicursos generar ... --simulado                  # lo mismo, sin red ni gasto
    uv run minicursos probar-test <carpeta> [--simulado]        # otro modelo responde el test
    uv run minicursos voz <carpeta> [--simulado]                # narración de cada lección
    uv run minicursos imagenes <carpeta> [--simulado]           # portada e imagen por lección
    uv run minicursos video <carpeta>                           # MP4 por lección con ffmpeg
    uv run minicursos todo --tema "..." --publico "..."       # todo lo anterior seguido
    uv run minicursos revisar                                   # app de revisión (Streamlit)
    uv run minicursos exportar <carpeta>                        # web, Moodle y SCORM de lo aprobado
    uv run minicursos prueba-registro   # flujo simulado, sin red, para ver el informe
    uv run minicursos informe <carpeta>  # rehace el informe.json de un curso
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from minicursos.calidad import aciertos, avisos_test
from minicursos.config import cargar_ajustes, cargar_precios
from minicursos.generacion.curso import cargar_curso, generar_texto_curso, nombre_carpeta
from minicursos.generacion.imagenes import generar_imagenes_curso
from minicursos.generacion.prueba_test import probar_tests_curso, prueba_vigente
from minicursos.generacion.voz import generar_voz_curso
from minicursos.precios import TablaPrecios
from minicursos.proveedores.base import llamar_registrando
from minicursos.proveedores.fabrica import (
    MODELO_AURA,
    crear_imagen,
    crear_proveedores,
    crear_revisor,
    crear_texto,
    crear_voz,
)
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, VozSimulada
from minicursos.registro import Registro, guardar_informe


def _resumen(ruta_informe: Path) -> str:
    informe = json.loads(ruta_informe.read_text(encoding="utf-8"))
    t = informe["total"]
    lineas = [
        f"Informe: {ruta_informe}",
        f"  llamadas: {t['llamadas']} (errores: {t['errores']})",
        f"  tokens: {t['tokens_entrada']} entrada / {t['tokens_salida']} salida",
        f"  caracteres de voz: {t['caracteres']}  neuronas: {t['neuronas']}",
        f"  segundos en llamadas: {t['segundos']}",
        f"  coste: {t['coste_usd']:.6f} USD = {t['coste_eur']:.6f} EUR",
    ]
    for pieza, datos in informe["por_pieza"].items():
        lineas.append(f"    {pieza}: {datos['coste_eur']:.6f} EUR, {datos['segundos']} s")
    return "\n".join(lineas)


def prueba_registro(carpeta: Path) -> Path:
    """Simula las llamadas de un curso de una lección con los precios de los modelos reales.

    Los textos son de mentira, pero el coste se calcula con las tarifas de los modelos
    elegidos, así que sirve para ver el formato del informe sin gastar nada.
    """
    ajustes = cargar_ajustes()
    datos = cargar_precios()
    registro = Registro(carpeta, TablaPrecios(datos), ajustes.secretos())

    texto = TextoSimulado(
        respuestas=["palabra " * 550],
        fallos_iniciales=1,
        proveedor="anthropic",
        modelo=ajustes.claude_modelo_borrador,
    )
    imagen = ImagenSimulada(proveedor="cloudflare", modelo=ajustes.modelo_imagen)
    if ajustes.proveedor_voz == "cloudflare":
        voz = VozSimulada(proveedor="cloudflare", modelo=MODELO_AURA)
    else:
        voz = VozSimulada(proveedor="edge", modelo=ajustes.voz_edge)

    # El primer intento falla a propósito para que se vea cómo queda un error en el informe
    for intento in (1, 2):
        try:
            llamar_registrando(
                registro, "leccion_1.texto", "texto", texto,
                lambda: texto.generar_texto("Eres un formador.", "Escribe la lección 1."),
                intento=intento,
            )
            break
        except RuntimeError:
            continue

    llamar_registrando(
        registro, "leccion_1.imagen", "imagen", imagen,
        lambda: imagen.generar_imagen("almacén ordenado"),
    )
    llamar_registrando(
        registro, "leccion_1.voz", "voz", voz,
        lambda: voz.generar_voz("x" * 2700),
    )
    return guardar_informe(registro, datos)


def generar(tema: str, publico: str, carpeta: Path | None, simulado: bool) -> Path:
    ajustes = cargar_ajustes()
    datos = cargar_precios()
    carpeta = carpeta or ajustes.carpeta_salida / nombre_carpeta(tema)
    carpeta.mkdir(parents=True, exist_ok=True)
    # Cada generación empieza con su registro limpio; si quiero conservar uno, cambio de carpeta
    (carpeta / "llamadas.jsonl").unlink(missing_ok=True)
    registro = Registro(carpeta, TablaPrecios(datos), ajustes.secretos())

    texto, texto_test = crear_texto(ajustes, simulado)
    curso = generar_texto_curso(tema, publico, carpeta, registro, texto, texto_test)
    curso = probar_tests_curso(curso, carpeta, registro, crear_revisor(ajustes, simulado))
    print(f"Curso: {curso.temario.titulo}")
    for leccion, test in zip(curso.lecciones, curso.tests, strict=True):
        print(
            f"  Lección {leccion.numero}: {leccion.titulo} "
            f"({leccion.palabras} palabras, {len(leccion.secciones)} secciones, "
            f"{len(test.preguntas)} preguntas)"
        )
        for aviso in avisos_test(test, prueba_vigente(curso, test.numero)):
            print(f"    Aviso para la revisión: {aviso}")
    return guardar_informe(registro, datos)


def probar_test(carpeta: Path, simulado: bool) -> Path:
    ajustes = cargar_ajustes()
    datos = cargar_precios()
    curso = cargar_curso(carpeta)
    registro = Registro(carpeta, TablaPrecios(datos), ajustes.secretos())
    curso = probar_tests_curso(curso, carpeta, registro, crear_revisor(ajustes, simulado))
    for test in curso.tests:
        prueba = prueba_vigente(curso, test.numero)
        total = len(test.preguntas)
        print(
            f"  Lección {test.numero} ({prueba.modelo}): sin la lección acierta "
            f"{aciertos(test, prueba.sin_leccion)} de {total}; con la lección, "
            f"{aciertos(test, prueba.con_leccion)} de {total}"
        )
        for aviso in avisos_test(test, prueba):
            print(f"    Aviso para la revisión: {aviso}")
    return guardar_informe(registro, datos)


def voz(carpeta: Path, simulado: bool) -> Path:
    ajustes = cargar_ajustes()
    datos = cargar_precios()
    curso = cargar_curso(carpeta)
    # El registro se añade al del texto: el informe es del curso entero
    registro = Registro(carpeta, TablaPrecios(datos), ajustes.secretos())
    proveedor = crear_voz(ajustes, simulado)

    curso = generar_voz_curso(curso, carpeta, registro, proveedor)
    for a in curso.audios:
        print(
            f"  Lección {a.numero}: {a.archivo} ({a.duracion_s:.1f} s, "
            f"{len(a.pistas)} diapositivas, voz {a.voz})"
        )
    return guardar_informe(registro, datos)


def imagenes(carpeta: Path, simulado: bool) -> Path:
    ajustes = cargar_ajustes()
    datos = cargar_precios()
    curso = cargar_curso(carpeta)
    registro = Registro(carpeta, TablaPrecios(datos), ajustes.secretos())
    proveedor = crear_imagen(ajustes, simulado)
    curso = generar_imagenes_curso(curso, carpeta, registro, proveedor)
    for im in curso.imagenes:
        print(f"  {im.pieza}: {im.archivo} ({im.ancho}x{im.alto})")
    return guardar_informe(registro, datos)


def video(carpeta: Path) -> Path:
    from minicursos.video import duracion_video, generar_videos_curso

    ajustes = cargar_ajustes()
    datos = cargar_precios()
    curso = cargar_curso(carpeta)
    registro = Registro(carpeta, TablaPrecios(datos), ajustes.secretos())
    for ruta in generar_videos_curso(curso, carpeta, registro):
        print(f"  {ruta.relative_to(carpeta).as_posix()} ({duracion_video(ruta):.1f} s)")
    return guardar_informe(registro, datos)


def todo(
    tema: str, publico: str, carpeta: Path | None, simulado: bool, paralelo: bool = False
) -> Path:
    from minicursos.generacion.completo import generar_curso_completo
    from minicursos.generacion.paralelo import generar_curso_paralelo

    ajustes = cargar_ajustes()
    datos = cargar_precios()
    carpeta = carpeta or ajustes.carpeta_salida / nombre_carpeta(tema)
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "llamadas.jsonl").unlink(missing_ok=True)
    registro = Registro(carpeta, TablaPrecios(datos), ajustes.secretos())
    inicio = time.perf_counter()
    generar = generar_curso_paralelo if paralelo else generar_curso_completo
    curso = generar(
        tema, publico, carpeta, registro, crear_proveedores(ajustes, simulado),
        avisar=lambda paso: print(f"- {paso}...", flush=True),
    )
    reloj = time.perf_counter() - inicio
    print(f"Curso: {curso.temario.titulo} en {carpeta}")
    ruta = guardar_informe(registro, datos)
    # El informe suma latencias; aquí apunto además el tiempo de reloj de principio a fin
    informe = json.loads(ruta.read_text(encoding="utf-8"))
    informe["tiempo_reloj_s"] = round(reloj, 1)
    ruta.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Tiempo de reloj: {reloj / 60:.1f} min")
    return ruta


def exportar(carpeta: Path) -> int:
    from minicursos.exportar import NadaQueExportar
    from minicursos.exportar import exportar as exportar_curso
    from minicursos.revision import cargar_revision

    try:
        r = exportar_curso(cargar_curso(carpeta), carpeta, cargar_revision(carpeta))
    except NadaQueExportar as e:
        print(e, file=sys.stderr)
        return 1
    print(f"Web estática: {r.carpeta / 'index.html'} (lecciones {r.lecciones})")
    if r.moodle:
        print(f"Moodle: {r.moodle} ({r.preguntas_moodle} preguntas)")
    print(f"SCORM 1.2: {r.scorm}")
    if r.omitidas:
        print("Sin aprobar, se quedan fuera: " + ", ".join(r.omitidas))
    return 0


def revisar() -> int:
    """Arranca la app de revisión. Es lo mismo que 'streamlit run src/minicursos/app.py'."""
    import subprocess

    from minicursos.config import RAIZ

    app = Path(__file__).with_name("app.py")
    # Desde la raíz del repo para que Streamlit lea .streamlit/config.toml
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app)], cwd=RAIZ)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="minicursos")
    sub = parser.add_subparsers(dest="orden", required=True)

    p = sub.add_parser("generar", help="genera temario, lecciones y test")
    p.add_argument("--tema", required=True)
    p.add_argument("--publico", required=True)
    p.add_argument("--carpeta", type=Path, default=None)
    p.add_argument("--simulado", action="store_true", help="sin red: respuestas de prueba")

    p = sub.add_parser("probar-test", help="otro modelo responde el test, sin y con la lección")
    p.add_argument("carpeta", type=Path)
    p.add_argument("--simulado", action="store_true", help="sin red: respuestas de prueba")

    p = sub.add_parser("voz", help="genera la narración de cada lección")
    p.add_argument("carpeta", type=Path)
    p.add_argument("--simulado", action="store_true", help="sin red: silencios de prueba")

    p = sub.add_parser("imagenes", help="genera la portada y una imagen por lección")
    p.add_argument("carpeta", type=Path)
    p.add_argument("--simulado", action="store_true", help="sin red: imágenes grises")

    p = sub.add_parser("video", help="monta un MP4 por lección con diapositivas y voz")
    p.add_argument("carpeta", type=Path)

    p = sub.add_parser("todo", help="genera el curso entero: texto, voz, imágenes y vídeo")
    p.add_argument("--tema", required=True)
    p.add_argument("--publico", required=True)
    p.add_argument("--carpeta", type=Path, default=None)
    p.add_argument("--simulado", action="store_true", help="sin red: respuestas de prueba")
    p.add_argument(
        "--paralelo", action="store_true", help="adelanta lo que no espera a nada (prueba)"
    )

    sub.add_parser("revisar", help="abre la app de revisión en el navegador")

    p = sub.add_parser("exportar", help="exporta lo aprobado: web, Moodle XML y SCORM 1.2")
    p.add_argument("carpeta", type=Path)

    p = sub.add_parser("prueba-registro", help="flujo simulado sin red para ver el informe")
    p.add_argument("--carpeta", type=Path, default=Path("salida/prueba-registro"))

    p = sub.add_parser("informe", help="rehace el informe.json de un curso")
    p.add_argument("carpeta", type=Path)

    args = parser.parse_args(argv)

    if args.orden == "generar":
        ruta = generar(args.tema, args.publico, args.carpeta, args.simulado)
    elif args.orden == "probar-test":
        ruta = probar_test(args.carpeta, args.simulado)
    elif args.orden == "voz":
        ruta = voz(args.carpeta, args.simulado)
    elif args.orden == "imagenes":
        ruta = imagenes(args.carpeta, args.simulado)
    elif args.orden == "video":
        ruta = video(args.carpeta)
    elif args.orden == "todo":
        ruta = todo(args.tema, args.publico, args.carpeta, args.simulado, args.paralelo)
    elif args.orden == "revisar":
        return revisar()
    elif args.orden == "exportar":
        return exportar(args.carpeta)
    elif args.orden == "prueba-registro":
        # Empiezo de cero para que el informe no acumule pruebas anteriores
        (args.carpeta / "llamadas.jsonl").unlink(missing_ok=True)
        ruta = prueba_registro(args.carpeta)
    else:
        if not (args.carpeta / "llamadas.jsonl").exists():
            print(f"No hay llamadas.jsonl en {args.carpeta}", file=sys.stderr)
            return 1
        datos = cargar_precios()
        ruta = guardar_informe(Registro(args.carpeta, TablaPrecios(datos)), datos)

    print(_resumen(ruta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
