"""Línea de comandos.

    uv run minicursos generar --tema "..." --publico "..."   # genera el texto del curso
    uv run minicursos generar ... --simulado                  # lo mismo, sin red ni gasto
    uv run minicursos probar-test <carpeta> [--simulado]        # otro modelo responde el test
    uv run minicursos voz <carpeta> [--simulado]                # narración de cada lección
    uv run minicursos imagenes <carpeta> [--simulado]           # portada e imagen por lección
    uv run minicursos video <carpeta>                           # MP4 por lección con ffmpeg
    uv run minicursos todo --tema "..." --publico "..."       # todo lo anterior seguido
    uv run minicursos normas <documentos> --tema "..." --publico "..."  # normas de la empresa
    uv run minicursos continuar <carpeta>                       # termina un curso a medias
    uv run minicursos revisar                                   # app de revisión (Streamlit)
    uv run minicursos exportar <carpeta>                        # web, Moodle y SCORM de lo aprobado
    uv run minicursos exportar <carpeta> --vista-previa         # borrador sin aprobar
    uv run minicursos observar <carpeta> [--html informe.html]  # tiempos, fallos y coste
    uv run minicursos informe <carpeta>  # rehace el informe.json de un curso
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from minicursos.calidad import aciertos, avisos_curso, avisos_documentos, avisos_normas, avisos_test
from minicursos.config import Ajustes, cargar_ajustes, cargar_precios
from minicursos.esquemas import Curso
from minicursos.generacion.contraste import contraste_vigente
from minicursos.generacion.curso import cargar_curso, generar_texto_curso, nombre_carpeta
from minicursos.generacion.imagenes import generar_imagenes_curso
from minicursos.generacion.prueba_test import probar_tests_curso, prueba_vigente
from minicursos.generacion.voz import generar_voz_curso
from minicursos.precios import TablaPrecios
from minicursos.proveedores.fabrica import (
    crear_imagen,
    crear_revisor,
    crear_texto,
    crear_voz,
)
from minicursos.registro import PresupuestoAgotado, Registro, guardar_informe


def _registro(carpeta: Path, datos: dict, ajustes: Ajustes) -> Registro:
    return Registro(carpeta, TablaPrecios(datos), ajustes.secretos(), ajustes.tope_gasto_eur)


def _anotar_en_revision(carpeta: Path, curso: Curso, tipo: str) -> None:
    """Rehacer piezas desde aquí cuenta igual que en la app: vuelven a pendiente."""
    from minicursos.revision import (
        ARCHIVO,
        cargar_revision,
        guardar_revision,
        piezas_del_curso,
        registrar_cambio,
    )

    if not (carpeta / ARCHIVO).exists():
        return
    revision = cargar_revision(carpeta)
    for pieza in piezas_del_curso(curso):
        if pieza.endswith(f".{tipo}"):
            registrar_cambio(revision, pieza, curso, "regenerada")
    guardar_revision(revision, carpeta)


def _avisos(curso: Curso) -> None:
    """Lo mismo que enseña la app a quien revisa."""
    for aviso in avisos_documentos(curso):
        print(f"    Aviso para la revisión, los documentos: {aviso}")
    for x in curso.lecciones if curso.normas else []:
        for aviso in avisos_normas(curso, x.numero, contraste_vigente(curso, x.numero)):
            print(f"    Aviso para la revisión, lección {x.numero}: {aviso}")
    for test in curso.tests:
        for aviso in avisos_test(test, prueba_vigente(curso, test.numero)):
            print(f"    Aviso para la revisión, lección {test.numero}: {aviso}")
    for aviso in avisos_curso(curso.tests):
        print(f"    Aviso para la revisión, los tests: {aviso}")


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


def generar(
    tema: str, publico: str, carpeta: Path | None, simulado: bool, rehacer: bool = False
) -> Path:
    from minicursos.generacion.lanzar import preparar_carpeta

    ajustes = cargar_ajustes()
    datos = cargar_precios()
    carpeta = carpeta or ajustes.carpeta_salida / nombre_carpeta(tema)
    preparar_carpeta(carpeta, rehacer)
    registro = _registro(carpeta, datos, ajustes)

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
    _avisos(curso)
    return guardar_informe(registro, datos)


def probar_test(carpeta: Path, simulado: bool) -> Path:
    ajustes = cargar_ajustes()
    datos = cargar_precios()
    curso = cargar_curso(carpeta)
    registro = _registro(carpeta, datos, ajustes)
    curso = probar_tests_curso(curso, carpeta, registro, crear_revisor(ajustes, simulado))
    for test in curso.tests:
        prueba = prueba_vigente(curso, test.numero)
        total = len(test.preguntas)
        print(
            f"  Lección {test.numero} ({prueba.modelo}): sin la lección acierta "
            f"{aciertos(test, prueba.sin_leccion)} de {total}; con la lección, "
            f"{aciertos(test, prueba.con_leccion)} de {total}"
        )
    _avisos(curso)
    return guardar_informe(registro, datos)


def voz(carpeta: Path, simulado: bool) -> Path:
    ajustes = cargar_ajustes()
    datos = cargar_precios()
    curso = cargar_curso(carpeta)
    # El registro se añade al del texto: el informe es del curso entero
    registro = _registro(carpeta, datos, ajustes)
    proveedor = crear_voz(ajustes, simulado)

    curso = generar_voz_curso(curso, carpeta, registro, proveedor)
    _anotar_en_revision(carpeta, curso, "voz")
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
    registro = _registro(carpeta, datos, ajustes)
    proveedor = crear_imagen(ajustes, simulado)
    curso = generar_imagenes_curso(curso, carpeta, registro, proveedor)
    _anotar_en_revision(carpeta, curso, "imagen")
    for im in curso.imagenes:
        print(f"  {im.pieza}: {im.archivo} ({im.ancho}x{im.alto})")
    return guardar_informe(registro, datos)


def video(carpeta: Path) -> Path:
    from minicursos.video import duracion_video, generar_videos_curso

    ajustes = cargar_ajustes()
    datos = cargar_precios()
    curso = cargar_curso(carpeta)
    registro = _registro(carpeta, datos, ajustes)
    for ruta in generar_videos_curso(curso, carpeta, registro):
        print(f"  {ruta.relative_to(carpeta).as_posix()} ({duracion_video(ruta):.1f} s)")
    _anotar_en_revision(carpeta, curso, "video")
    return guardar_informe(registro, datos)


def todo(
    tema: str, publico: str, carpeta: Path | None, simulado: bool, en_serie: bool, rehacer: bool
) -> Path:
    from minicursos.generacion.lanzar import generar_todo

    ajustes = cargar_ajustes()
    carpeta = carpeta or ajustes.carpeta_salida / nombre_carpeta(tema)
    curso, reloj = generar_todo(
        tema, publico, carpeta, ajustes, cargar_precios(), simulado, en_serie, rehacer,
        avisar=lambda paso: print(f"- {paso}...", flush=True),
    )
    print(f"Curso: {curso.temario.titulo} en {carpeta}")
    print(f"Tiempo de reloj: {reloj / 60:.1f} min")
    _avisos(curso)
    return carpeta / "informe.json"


def normas(
    documentos: list[Path], tema: str, publico: str, carpeta: Path | None, simulado: bool,
    rehacer: bool,
) -> Path | None:
    from minicursos.documentos import DocumentoNoValido
    from minicursos.generacion.normas import CarpetaOcupada, extraer_normas, preparar_lista
    from minicursos.normas import ruta_normas

    ajustes = cargar_ajustes()
    datos = cargar_precios()
    carpeta = carpeta or ajustes.carpeta_salida / nombre_carpeta(tema)
    try:
        archivos = [(d.name, d.read_bytes()) for d in documentos]
        lista = preparar_lista(tema, publico, archivos, carpeta, rehacer)
    except (DocumentoNoValido, CarpetaOcupada, OSError) as e:
        print(e, file=sys.stderr)
        return None
    if not simulado and not lista.terminada:
        print("El texto de los documentos se manda a la API de Anthropic.")
    registro = _registro(carpeta, datos, ajustes)
    try:
        with registro.seguir("sacar normas"):
            lista = extraer_normas(
                lista, carpeta, registro, crear_texto(ajustes, simulado)[0],
                avisar=lambda paso: print(f"- {paso}...", flush=True),
            )
    finally:
        ruta = guardar_informe(registro, datos)
    for aviso in lista.avisos:
        print(f"  Aviso: {aviso}")
    for n in lista.normas:
        espera = "" if n in lista.utilizables else " [en espera]"
        print(f"  {n.id}{espera}: {' '.join(n.que.split())} ({n.origen})")
        for aviso in n.avisos:
            print(f"      Aviso: {aviso}")
    for c in lista.contradicciones:
        print(f"  Se contradicen {' y '.join(c.normas)}: {c.motivo}")
    for d in lista.descartadas:
        print(f"  Descartada: {' '.join(d.que.split())} ({d.motivo})")
    print(
        f"{len(lista.normas)} normas, {len(lista.utilizables)} listas para el curso. "
        f"Lista para leer: {ruta_normas(carpeta).with_suffix('.md')}\n"
        f"Para generar el curso con ellas: minicursos continuar \"{carpeta}\""
    )
    return ruta


def observar(carpeta: Path, html: Path | None) -> int:
    from minicursos.observabilidad import pagina_html, texto_resumen
    from minicursos.registro import leer_llamadas

    llamadas = leer_llamadas(carpeta)
    if not llamadas:
        print(f"No hay llamadas registradas en {carpeta}", file=sys.stderr)
        return 1
    print(texto_resumen(llamadas))
    if html:
        html.write_text(pagina_html(f"Generación de {carpeta.name}", llamadas), encoding="utf-8")
        print(f"\nInforme: {html}")
    return 0


def exportar(carpeta: Path, solo_vista_previa: bool = False) -> int:
    from minicursos.exportar import NadaQueExportar, vista_previa
    from minicursos.exportar import exportar as exportar_curso
    from minicursos.revision import cargar_revision

    try:
        if solo_vista_previa:
            print(f"Borrador sin revisar: {vista_previa(cargar_curso(carpeta), carpeta)}")
            return 0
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


REHACER = "genera aunque en la carpeta haya piezas aprobadas, que se pierden"


def _ejecutar(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="minicursos")
    sub = parser.add_subparsers(dest="orden", required=True)

    p = sub.add_parser("generar", help="genera temario, lecciones y test")
    p.add_argument("--tema", required=True)
    p.add_argument("--publico", required=True)
    p.add_argument("--carpeta", type=Path, default=None)
    p.add_argument("--simulado", action="store_true", help="sin red: respuestas de prueba")
    p.add_argument("--rehacer", action="store_true", help=REHACER)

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
    p.add_argument("--en-serie", action="store_true", help="de una en una, sin adelantar nada")
    p.add_argument("--rehacer", action="store_true", help=REHACER)

    p = sub.add_parser("normas", help="saca las normas de los documentos de una empresa")
    p.add_argument("documentos", type=Path, nargs="+", help="PDF con texto, .docx, .txt o .md")
    p.add_argument("--tema", required=True)
    p.add_argument("--publico", required=True)
    p.add_argument("--carpeta", type=Path, default=None)
    p.add_argument("--simulado", action="store_true", help="sin red: copia frases del texto")
    p.add_argument("--rehacer", action="store_true", help="borra la lista que hubiera")

    p = sub.add_parser("continuar", help="termina un curso a medias o lo genera desde sus normas")
    p.add_argument("carpeta", type=Path)
    p.add_argument("--simulado", action="store_true", help="sin red: respuestas de prueba")

    sub.add_parser("revisar", help="abre la app de revisión en el navegador")

    p = sub.add_parser("exportar", help="exporta lo aprobado: web, Moodle XML y SCORM 1.2")
    p.add_argument("carpeta", type=Path)
    p.add_argument("--vista-previa", action="store_true", help="todo, con aviso de borrador")

    p = sub.add_parser("observar", help="tiempos, fallos, coste y cuellos de botella")
    p.add_argument("carpeta", type=Path)
    p.add_argument("--html", type=Path, default=None, help="guarda también un informe en HTML")

    p = sub.add_parser("informe", help="rehace el informe.json de un curso")
    p.add_argument("carpeta", type=Path)

    args = parser.parse_args(argv)

    if args.orden == "generar":
        ruta = generar(args.tema, args.publico, args.carpeta, args.simulado, args.rehacer)
    elif args.orden == "probar-test":
        ruta = probar_test(args.carpeta, args.simulado)
    elif args.orden == "voz":
        ruta = voz(args.carpeta, args.simulado)
    elif args.orden == "imagenes":
        ruta = imagenes(args.carpeta, args.simulado)
    elif args.orden == "video":
        ruta = video(args.carpeta)
    elif args.orden == "todo":
        ruta = todo(
            args.tema, args.publico, args.carpeta, args.simulado, args.en_serie, args.rehacer
        )
    elif args.orden == "normas":
        ruta = normas(
            args.documentos, args.tema, args.publico, args.carpeta, args.simulado, args.rehacer
        )
        if ruta is None:
            return 1
    elif args.orden == "continuar":
        from minicursos.generacion.lanzar import SinNormas, continuar

        try:
            curso = continuar(args.carpeta, cargar_ajustes(), cargar_precios(), args.simulado)
        except SinNormas as e:
            print(e, file=sys.stderr)
            return 1
        _avisos(curso)
        ruta = args.carpeta / "informe.json"
    elif args.orden == "revisar":
        return revisar()
    elif args.orden == "exportar":
        return exportar(args.carpeta, args.vista_previa)
    elif args.orden == "observar":
        return observar(args.carpeta, args.html)
    else:
        if not (args.carpeta / "llamadas.jsonl").exists():
            print(f"No hay llamadas.jsonl en {args.carpeta}", file=sys.stderr)
            return 1
        datos = cargar_precios()
        ruta = guardar_informe(Registro(args.carpeta, TablaPrecios(datos)), datos)

    print(_resumen(ruta))
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return _ejecutar(argv)
    except PresupuestoAgotado as e:
        # No es un fallo del programa: basta con el mensaje, sin la traza
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
