"""App de revisión: una pieza cada vez, y la apruebo, la edito o la regenero.

A la izquierda está el curso con lo que falta; en el centro, la pieza que toca. Al aprobar
se pasa sola a la siguiente pendiente.

Se arranca con `uv run minicursos revisar` (o `streamlit run src/minicursos/app.py`).
Todo lo que se decide aquí queda en revision.json, dentro de la carpeta del curso, y
lo que se regenera pasa por el mismo registro de coste que la generación inicial.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st
from pydantic import ValidationError

from minicursos.archivos import dentro_del_curso
from minicursos.calidad import (
    AVISO_TEST_SIN_LECCION,
    aciertos,
    avisos_curso,
    avisos_documentos,
    avisos_normas,
    avisos_pregunta,
    todo_se_acierta_sin_leccion,
)
from minicursos.config import RAIZ, cargar_ajustes, cargar_precios, tiempo_orientativo
from minicursos.documentos import EXTENSIONES
from minicursos.edicion_normas import (
    CitaNoEncontrada,
    aceptar,
    anadir,
    corregir,
    decidir,
    en_su_sitio,
    quitar,
    recuperar,
)
from minicursos.esquemas import (
    Caso,
    Curso,
    Decision,
    Leccion,
    LeccionPlan,
    Practica,
    Pregunta,
    Seccion,
    Temario,
    Termino,
)
from minicursos.esquemas import TestLeccion as Test
from minicursos.generacion import regenerar as regen
from minicursos.generacion.contraste import contraste_vigente
from minicursos.generacion.curso import cargar_curso, nombre_carpeta
from minicursos.generacion.prueba_test import prueba_vigente
from minicursos.normas import ListaNormas, Norma, cargar_normas, guardar_normas, ruta_normas
from minicursos.observabilidad import (
    alertas,
    cascada_svg,
    cuellos_de_botella,
    ejecuciones,
    por_modelo,
)
from minicursos.precios import TablaPrecios
from minicursos.proveedores.fabrica import crear_proveedores
from minicursos.registro import Registro, construir_informe, guardar_informe, tachar_secretos
from minicursos.revision import (
    NoSePuedeAprobar,
    Revision,
    aprobar,
    caducar_aprobaciones,
    cargar_revision,
    devolver_a_pendiente,
    guardar_revision,
    piezas_del_curso,
    registrar_cambio,
    resumen,
)
from minicursos.subtitulos import frases_leccion, webvtt

st.set_page_config(page_title="Revisión de minicursos", layout="wide")

# Solo espacio y tamaños: los colores van en .streamlit/config.toml
st.html("""<style>
.block-container { max-width: 1120px; padding-top: 2.4rem; }
[data-testid="stSidebar"] .stButton button { justify-content: flex-start; min-height: 2.2rem;
  padding: .2rem .7rem; font-weight: 500; }
[data-testid="stSidebar"] .stButton button > div { justify-content: flex-start; width: 100%; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: .35rem; }
[data-testid="stMain"] .stButton button { min-height: 2.8rem; }
h1 { letter-spacing: -.02em; } h2, h3 { letter-spacing: -.01em; }
</style>""")

NOMBRES = {
    "texto": "Texto", "practica": "Práctica", "test": "Test", "imagen": "Imágenes",
    "voz": "Narración", "video": "Vídeo",
}

# Lo que Streamlit leería como formato en un texto que viene de fuera
MARKDOWN = str.maketrans({c: f"\\{c}" for c in "\\`*_{}[]()#$<>~:|"})

# Streamlit no deja cambiar el valor de un widget después de pintarlo, así que los
# formularios que se guardan piden aquí, al principio de la siguiente pasada, que se
# cierre su modo edición
for _pieza in st.session_state.pop("cerrar_edicion", []):
    st.session_state[f"editar_{_pieza}"] = False

ajustes = cargar_ajustes()
datos_precios = cargar_precios()
tabla = TablaPrecios(datos_precios)

base = ajustes.carpeta_salida
if not base.is_absolute():
    base = RAIZ / base


def lineas(texto: str) -> list[str]:
    return [x.strip() for x in texto.splitlines() if x.strip()]


def errores_validacion(e: ValidationError) -> str:
    return "\n".join(
        # Pydantic antepone "Value error, " a los mensajes de los validadores propios
        f"- {'.'.join(str(p) for p in err['loc']) or 'general'}: "
        f"{err['msg'].removeprefix('Value error, ')}"
        for err in e.errors()
    )


def registro_de(carpeta: Path) -> Registro:
    return Registro(carpeta, tabla, ajustes.secretos(), ajustes.tope_gasto_eur)


def error_visible(e: Exception) -> str:
    return tachar_secretos(str(e), ajustes.secretos())


# --- Barra lateral: elegir curso, modo y generar uno nuevo -------------------------

# El último en el que se ha trabajado, el primero
def _ultimo_cambio(carpeta: Path) -> float:
    return max(
        x.stat().st_mtime for x in (carpeta / "curso.json", ruta_normas(carpeta)) if x.exists()
    )


# También los que solo tienen la lista de normas, a la espera de que alguien la revise
cursos = sorted(
    {p.parent for p in base.glob("*/curso.json")}
    | {p.parents[1] for p in base.glob("*/documentos/normas.json")},
    key=_ultimo_cambio, reverse=True,
)

with st.sidebar:
    st.header("Minicursos")
    hay_claves = bool(ajustes.anthropic_api_key and ajustes.cloudflare_api_token)
    simulado = st.toggle(
        "Modo simulado (sin red ni gasto)", value=not hay_claves, key="simulado",
        help="Genera con respuestas de prueba. Sirve para enseñar la app sin claves.",
    )
    if not hay_claves and not simulado:
        st.warning("Faltan claves en el .env: solo funcionará el modo simulado.")

    # El desplegable es un widget: el curso recién generado se elige antes de pintarlo
    if (nuevo := st.session_state.pop("curso_nuevo", None)) in cursos:
        st.session_state["curso_elegido"] = nuevo
    carpeta = None
    if cursos:
        carpeta = st.selectbox(
            "Curso", cursos, format_func=lambda p: p.name, key="curso_elegido"
        )
    else:
        st.info(f"Todavía no hay cursos en {base}")

    with st.expander("Generar un curso nuevo", expanded=not cursos):
        with st.form("nuevo_curso"):
            tema = st.text_input("Tema", placeholder="Prevención de riesgos en almacén")
            publico = st.text_input("Público", placeholder="operarios nuevos")
            subidos = st.file_uploader(
                "Documentos de la empresa (opcional)", type=[x[1:] for x in EXTENSIONES],
                accept_multiple_files=True, key="documentos",
                help="Procedimientos, manuales, evaluación de riesgos. Primero sale la lista de "
                     "normas para que la revises, y después se genera el curso.",
            )
            st.caption(
                "Con documentos, el botón solo saca la lista de normas; el curso se genera "
                "después de revisarla. Su texto va a Anthropic. Lo que cuente el curso va además "
                "a Microsoft para la voz, con un servicio que no es oficial, y a Cloudflare "
                "para las imágenes. El curso exportado lleva frases literales de los "
                "documentos. No subas nada que no pueda salir de la empresa."
            )
            tiempo = tiempo_orientativo()
            enviar = st.form_submit_button(f"Generar ({tiempo})" if tiempo else "Generar")
        if enviar:
            if len(tema.strip()) < 3 or len(publico.strip()) < 3:
                st.error("Pon un tema y un público.")
            else:
                from minicursos.generacion.lanzar import generar_todo, sacar_normas

                destino = base / nombre_carpeta(tema)
                if destino in cursos:
                    st.error(f"Ya hay un curso en {destino.name}; cambia el tema o bórralo.")
                elif subidos:
                    with st.status("Leyendo los documentos...", expanded=True) as estado:
                        try:
                            sacar_normas(
                                tema.strip(), publico.strip(),
                                [(x.name, x.getvalue()) for x in subidos], destino, ajustes,
                                datos_precios, simulado, avisar=st.write,
                            )
                        except Exception as e:  # noqa: BLE001 - se enseña en la app
                            estado.update(label="No se han podido sacar las normas",
                                          state="error")
                            st.error(error_visible(e))
                            if ruta_normas(destino).exists():
                                st.info("Lo leído está guardado. Recarga la página, elige "
                                        f"«{destino.name}» y pulsa Seguir leyendo.")
                            st.stop()
                    st.session_state["curso_nuevo"] = destino
                    st.rerun()
                else:
                    with st.status("Generando el curso...", expanded=True) as estado:
                        try:
                            generar_todo(
                                tema.strip(), publico.strip(), destino, ajustes,
                                datos_precios, simulado, avisar=st.write,
                            )
                            estado.update(label="Curso generado", state="complete")
                        except Exception as e:  # noqa: BLE001 - se enseña en la app
                            estado.update(label="La generación falló", state="error")
                            st.error(error_visible(e))
                            if (destino / "curso.json").exists():
                                ruta = (
                                    destino.relative_to(RAIZ)
                                    if destino.is_relative_to(RAIZ) else destino
                                )
                                st.info(
                                    "Lo hecho hasta aquí está guardado. Para terminarlo sin "
                                    "pagarlo otra vez: `python -m uv run minicursos continuar "
                                    f'"{ruta.as_posix()}"`'
                                )
                            st.stop()
                    st.session_state["curso_nuevo"] = destino
                    st.rerun()

if carpeta is None:
    st.title("Revisión de minicursos")
    st.write("Genera un curso desde la barra lateral para empezar.")
    st.stop()

revision: Revision = cargar_revision(carpeta)


def guardar_y_recargar() -> None:
    guardar_revision(revision, carpeta)
    st.rerun()


def cronometro() -> None:
    # El tiempo de revisión es lo que decide si se llega a las 24 horas, así que se mide
    fila = st.container(horizontal=True, vertical_alignment="center")
    if revision.sesion_abierta:
        if fila.button("Parar el cronómetro", key="cronometro", icon=":material/stop_circle:"):
            revision.terminar_sesion()
            guardar_y_recargar()
        fila.caption(f"Contando desde las {revision.sesion_abierta.inicio.astimezone():%H:%M}. "
                     f"Llevas {revision.minutos:.0f} min en este curso.")
    else:
        if fila.button("Empezar a contar", key="cronometro", icon=":material/timer:"):
            revision.empezar_sesion()
            guardar_y_recargar()
        fila.caption(
            f"Llevas {revision.minutos:.0f} min de revisión en este curso."
            if revision.sesiones else "Mide cuánto tardas en revisar el curso."
        )


# --- Normas de los documentos: se enseñan igual antes y después de generar el curso --------
# Todo lo que viene de un documento va con st.text o escapado: es texto de otros

lista_normas = cargar_normas(carpeta) if ruta_normas(carpeta).exists() else None
fragmentos = lista_normas.fragmentos if lista_normas else []


def frase(texto: str) -> str:
    return texto[0].upper() + texto[1:] + ("" if texto.endswith((".", "?")) else ".")


def ver_original(norma: Norma) -> None:
    """El párrafo del documento con la cita marcada."""
    st.caption(norma.origen.translate(MARKDOWN))
    if partes := en_su_sitio(norma, fragmentos):
        antes, cita, despues = (escape(x) for x in partes)
        st.html(
            '<div style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:.92rem;'
            'border-left:3px solid #cfdadd;padding-left:12px">'
            f'{antes}<mark style="background:#ffe9a8;color:inherit">{cita}</mark>{despues}</div>'
        )
    elif norma.cita:
        st.text(f"«{norma.cita}»")


def formulario_norma(clave: str, norma: Norma | None, guardar) -> None:
    """guardar(que, quien, cuando, cita) puede rechazar la cita; entonces digo por qué."""
    with st.form(f"form_norma_{clave}", clear_on_submit=norma is None):
        campos = (
            st.text_area("Qué hay que hacer", norma.que if norma else "", key=f"que_{clave}"),
            st.text_input("Quién", norma.quien if norma else "", key=f"quien_{clave}"),
            st.text_input("Cuándo", norma.cuando if norma else "", key=f"cuando_{clave}"),
            st.text_area(
                "Cita, copiada del documento", norma.cita if norma else "", key=f"cita_{clave}",
                help="Sin cita también vale, pero la norma queda marcada.",
            ),
        )
        enviado = st.form_submit_button("Guardar" if norma else "Añadir")
    if enviado:
        try:
            guardar(*campos)
        except CitaNoEncontrada as e:
            st.error(str(e))
        except ValidationError as e:
            st.error("No se ha guardado:\n\n" + errores_validacion(e))
        else:
            guardar_y_recargar()


def tarjeta_norma(norma: Norma, guardar, estado: str = "") -> None:
    st.text(f"{norma.id}. {norma.que}")
    detalles = [f"{k}: {v}" for k, v in (("Quién", norma.quien), ("Cuándo", norma.cuando)) if v]
    if detalles:
        st.text(" · ".join(detalles))
    if estado:
        st.markdown(f":orange[{estado}]")
    ver_original(norma)
    for aviso in norma.avisos:
        st.warning(frase(aviso).translate(MARKDOWN))
    with st.expander("Corregir"):
        formulario_norma(norma.id, norma, guardar)


def pagina_lista(lista: ListaNormas) -> None:
    """Antes de generar: aquí se decide con qué normas se escribe el curso."""
    from minicursos.generacion.lanzar import continuar, seguir_con_normas

    def cambiar(funcion, *args) -> None:
        funcion(lista, *args)
        guardar_normas(lista, carpeta)

    def cambiar_y_recargar(funcion, *args) -> None:
        cambiar(funcion, *args)
        st.rerun()

    def trabajar(titulo: str, funcion) -> None:
        with st.status(titulo, expanded=True) as estado:
            try:
                funcion(carpeta, ajustes, datos_precios, simulado, avisar=st.write)
            except Exception as e:  # noqa: BLE001 - se enseña en la app
                estado.update(label="No ha terminado", state="error")
                st.error(error_visible(e))
                st.stop()
        st.rerun()

    st.title(f"Normas para «{lista.tema.translate(MARKDOWN)}»")
    st.write("Esto es lo que dicen los documentos. Corrige la lista antes de generar: el curso "
             "se escribe solo con estas normas.")
    en_espera = len(lista.normas) - len(lista.utilizables)
    gastado = construir_informe(registro_de(carpeta), datos_precios)["total"]["coste_eur"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Listas para el curso", len(lista.utilizables))
    c2.metric("En espera", en_espera)
    c3.metric("Coste hasta ahora", f"{gastado:.4f} €")
    cronometro()
    for aviso in lista.avisos:
        st.warning(frase(aviso).translate(MARKDOWN))

    if not lista.terminada:
        st.warning("La lista está a medias: faltan documentos por leer o por comparar.")
        if st.button("Seguir leyendo", key="seguir_leyendo", type="primary"):
            trabajar("Leyendo lo que falta...", seguir_con_normas)
        return

    if lista.contradicciones:
        st.subheader("Se contradicen")
        for i, c in enumerate(lista.contradicciones):
            chocan = [n for n in map(lista.norma, c.normas) if n]
            clave = "_".join(c.normas)
            with st.container(border=True):
                st.text(c.motivo)
                for n in chocan:
                    st.text(f"{n.id}. {n.que}")
                    ver_original(n)
                with st.form(f"form_choque_{clave}"):
                    vale = st.radio(
                        "¿Cuál vale?", [*c.normas, "todas"], index=None, key=f"vale_{clave}",
                        format_func=lambda x: (
                            "Todas: no se contradicen" if x == "todas" else f"Solo {x}"
                        ),
                    )
                    if st.form_submit_button("Decidir"):
                        if vale:
                            cambiar_y_recargar(decidir, i, None if vale == "todas" else vale)
                        st.error("Elige una opción.")

    st.subheader("Normas")
    for n in lista.normas:
        estado = (
            "En espera: se contradice con otra" if n.id in lista.en_conflicto
            else "En espera: parece una orden para el modelo" if n.retenida else ""
        )
        with st.container(border=True):
            tarjeta_norma(
                n, lambda *campos, quien=n.id: cambiar(corregir, quien, *campos), estado
            )
            fila = st.container(horizontal=True)
            if n.retenida and fila.button("Es una norma, aceptarla", key=f"aceptar_{n.id}"):
                cambiar_y_recargar(aceptar, n.id)
            if fila.button("Quitar", key=f"quitar_{n.id}"):
                cambiar_y_recargar(quitar, n.id)
    with st.expander("Añadir una norma"):
        formulario_norma("nueva", None, lambda *campos: cambiar(anadir, *campos))
    if lista.quitadas:
        with st.expander(f"Quitadas ({len(lista.quitadas)})"):
            for n in lista.quitadas:
                st.text(f"{n.id}. {n.que}")
                if st.button("Recuperar", key=f"recuperar_{n.id}"):
                    cambiar_y_recargar(recuperar, n.id)
    ver_descartadas(lista)

    st.subheader("Generar el curso")
    if lista.sin_comparar:
        st.info("Has cambiado normas desde la última comparación.")
        if st.button("Buscar contradicciones otra vez", key="comparar"):
            trabajar("Comparando las normas...", seguir_con_normas)
    if en_espera:
        st.warning(f"{en_espera} normas siguen en espera y se quedarían fuera.")
    tiempo = tiempo_orientativo()
    if st.button(
        f"Generar con {len(lista.utilizables)} normas" + (f" ({tiempo})" if tiempo else ""),
        key="generar_con_normas", type="primary", disabled=not lista.utilizables,
    ):
        trabajar("Generando el curso...", continuar)


def ver_descartadas(lista: ListaNormas) -> None:
    if lista.descartadas:
        with st.expander(f"Descartadas por el código ({len(lista.descartadas)})"):
            for d in lista.descartadas:
                st.text(f"{d.que}\nCita propuesta: «{d.cita}»\nMotivo: {d.motivo}")


if not (carpeta / "curso.json").exists():
    pagina_lista(lista_normas)
    st.stop()

curso: Curso = cargar_curso(carpeta)
informe = construir_informe(registro_de(carpeta), datos_precios)

# Lo aprobado que haya cambiado fuera de la app vuelve a pendiente
if caducadas := caducar_aprobaciones(revision, curso, carpeta):
    guardar_revision(revision, carpeta)
    st.session_state["aviso_global"] = (
        f"{len(caducadas)} piezas aprobadas vuelven a pendiente porque no consta que sigan "
        "igual que cuando se aprobaron. Cada una dice por qué."
    )
piezas = piezas_del_curso(curso)


def nombre_pieza(pieza: str) -> str:
    if pieza == "normas":
        return "Normas de la empresa"
    if pieza == "temario":
        return "Temario"
    if pieza == "portada.imagen":
        return "Portada"
    n, tipo = pieza.removeprefix("leccion_").split(".")
    return f"Lección {n}: {NOMBRES[tipo].lower()}"


def siguiente_pendiente(desde: str) -> str | None:
    """La próxima por aprobar, dando la vuelta al llegar al final."""
    i = piezas.index(desde)
    return next(
        (p for p in piezas[i + 1:] + piezas[:i] if revision.de(p).estado != "aprobada"), None
    )


# --- Piezas: cabecera, botones y formularios ----------------------------------------

def cerrar_edicion(pieza: str) -> None:
    st.session_state.setdefault("cerrar_edicion", []).append(pieza)


def ejecutar_regeneracion(pieza: str, indicaciones: str = "") -> None:
    registro = registro_de(carpeta)
    try:
        with st.spinner(f"Regenerando {nombre_pieza(pieza).lower()}..."):
            regen.regenerar(
                pieza, curso, carpeta, registro, crear_proveedores(ajustes, simulado),
                indicaciones,
            )
    except Exception as e:  # noqa: BLE001 - quien revisa tiene que ver qué ha fallado
        st.error(f"No se ha podido regenerar {nombre_pieza(pieza)}: {error_visible(e)}")
        guardar_informe(registro, datos_precios)
        return
    registrar_cambio(revision, pieza, curso, "regenerada")
    guardar_informe(registro, datos_precios)
    guardar_y_recargar()


def ejecutar_prueba_test(numero: int) -> None:
    registro = registro_de(carpeta)
    try:
        with st.spinner("Respondiendo el test sin la lección y con ella..."):
            regen.probar_test(
                curso, numero, carpeta, registro, crear_proveedores(ajustes, simulado)
            )
    except Exception as e:  # noqa: BLE001 - quien revisa tiene que ver qué ha fallado
        st.error(f"No se ha podido probar el test: {error_visible(e)}")
        guardar_informe(registro, datos_precios)
        return
    guardar_informe(registro, datos_precios)
    # La prueba no cambia el test, así que no toca su estado de revisión
    guardar_y_recargar()


def ejecutar_contraste(numero: int) -> None:
    registro = registro_de(carpeta)
    try:
        with st.spinner("Comparando la lección con sus normas..."):
            regen.contrastar(
                curso, numero, carpeta, registro, crear_proveedores(ajustes, simulado)
            )
    except Exception as e:  # noqa: BLE001 - quien revisa tiene que ver qué ha fallado
        st.error(f"No se ha podido contrastar: {error_visible(e)}")
        guardar_informe(registro, datos_precios)
        return
    guardar_informe(registro, datos_precios)
    guardar_y_recargar()


def gasto_pieza(pieza: str) -> dict | None:
    """Las imágenes de las secciones se registran aparte, pero se revisan juntas."""
    nombre, _, tipo = pieza.partition(".")
    grupos = [
        v for k, v in informe["por_pieza"].items()
        if k == pieza or (tipo == "imagen" and k.startswith(f"{nombre}_seccion_"))
    ]
    if not grupos:
        return None
    return {k: sum(g[k] for g in grupos) for k in ("coste_eur", "segundos")}


def cabecera(pieza: str, titulo: str) -> None:
    e = revision.de(pieza)
    if e.desactualizada:
        etiqueta = ":red[Desactualizada]"
    elif e.estado == "aprobada":
        etiqueta = ":green[Aprobada]"
    else:
        etiqueta = ":orange[Pendiente]"
    st.markdown(f"## {titulo}\n{etiqueta}")
    detalles = []
    if e.editada_a_mano:
        detalles.append("editada a mano")
    if e.regeneraciones:
        veces = "1 vez" if e.regeneraciones == 1 else f"{e.regeneraciones} veces"
        detalles.append(f"regenerada {veces}")
    gasto = gasto_pieza(pieza)
    if gasto:
        detalles.append(f"{gasto['coste_eur']:.4f} € y {gasto['segundos']:.1f} s en total")
    if detalles:
        st.caption(" · ".join(detalles))
    if e.aviso:
        st.warning(e.aviso)


def botones(pieza: str, editable: bool = True, con_indicaciones: bool = False) -> bool:
    """Pinta los botones de la pieza y devuelve si está en modo edición."""
    e = revision.de(pieza)
    # Fila horizontal: con columnas fijas los botones se cortaban en pantallas estrechas
    fila = st.container(horizontal=True, vertical_alignment="center")
    if e.estado == "aprobada":
        if fila.button("Devolver a pendiente", key=f"pendiente_{pieza}"):
            devolver_a_pendiente(revision, pieza)
            guardar_y_recargar()
    elif fila.button(
        "Aprobar y seguir", key=f"aprobar_{pieza}", type="primary", disabled=e.desactualizada
    ):
        try:
            aprobar(revision, pieza, curso, carpeta)
            # La pieza elegida es un widget: se cambia al empezar la siguiente pasada
            if pendiente := siguiente_pendiente(pieza):
                st.session_state["ir_a"] = pendiente
            guardar_y_recargar()
        except NoSePuedeAprobar as error:
            st.error(str(error))
    editando = False
    if editable:
        editando = fila.toggle("Editar", key=f"editar_{pieza}")
    if pieza not in ("normas", "temario"):
        with fila.popover("Regenerar"):
            indicaciones = ""
            if con_indicaciones:
                indicaciones = st.text_area(
                    "Indicaciones (opcional)", key=f"indicaciones_{pieza}",
                    placeholder="Más ejemplos de carretillas, frases más cortas...",
                )
            if e.editada_a_mano:
                st.caption("Se perderán los cambios hechos a mano.")
            if st.button("Regenerar ahora", key=f"regenerar_{pieza}"):
                ejecutar_regeneracion(pieza, indicaciones)
    return editando


def guardar_edicion(pieza: str, aplicar) -> None:
    """aplicar() construye y guarda la pieza; si no valida, enseño por qué."""
    try:
        aplicar()
    except ValidationError as e:
        st.error("No se ha guardado. Esto no cumple las reglas del curso:\n\n"
                 + errores_validacion(e))
        return
    desactualizadas = registrar_cambio(revision, pieza, curso, "editada")
    cerrar_edicion(pieza)
    if desactualizadas:
        st.session_state["aviso_global"] = (
            "Guardado. Hay que regenerar: "
            + ", ".join(nombre_pieza(p).lower() for p in desactualizadas)
        )
    guardar_y_recargar()


def pieza_normas() -> None:
    cabecera("normas", f"Normas de la empresa ({len(curso.normas)})")
    botones("normas", editable=False)
    st.write("El curso está escrito con estas normas. Comprueba que cada una dice lo mismo que "
             "su cita: sin aprobar la lista no se exporta nada.")
    st.caption("Si corriges una, las lecciones que la usan vuelven a pendiente. Para añadir o "
               "quitar normas hay que generar otro curso.")

    def guardar(quien: str, *campos: str) -> None:
        regen.editar_norma(curso, carpeta, quien, *campos)
        registrar_cambio(revision, "normas", curso, "editada")

    for n in curso.normas:
        with st.container(border=True):
            tarjeta_norma(n, lambda *campos, quien=n.id: guardar(quien, *campos))
    if lista_normas:
        dentro = {n.id for n in curso.normas}
        fuera = [n for n in lista_normas.normas + lista_normas.quitadas if n.id not in dentro]
        if fuera:
            with st.expander(f"No entraron en el curso ({len(fuera)})"):
                for n in fuera:
                    st.text(f"{n.id}. {n.que}")
                    ver_original(n)
        ver_descartadas(lista_normas)


def avisar_de_las_normas(numero: int | None = None) -> None:
    avisos = (
        avisos_documentos(curso) if numero is None
        else avisos_normas(curso, numero, contraste_vigente(curso, numero))
    )
    for aviso in avisos:
        st.warning(frase(aviso).translate(MARKDOWN))
    if numero and curso.normas and contraste_vigente(curso, numero) is None:
        if st.button("Contrastar con las normas", key=f"contrastar_{numero}"):
            ejecutar_contraste(numero)


def pieza_temario() -> None:
    t = curso.temario
    cabecera("temario", "Temario")
    if botones("temario"):
        with st.form("form_temario"):
            titulo = st.text_input("Título del curso", t.titulo)
            descripcion = st.text_area("Descripción", t.descripcion)
            objetivos = st.text_area("Objetivos del curso (uno por línea)",
                                     "\n".join(t.objetivos))
            planes = []
            for plan in t.lecciones:
                st.markdown(f"**Lección {plan.numero}**")
                planes.append((
                    plan.numero,
                    st.text_input("Título", plan.titulo, key=f"t_plan_{plan.numero}"),
                    st.text_area("Objetivos (uno por línea)", "\n".join(plan.objetivos),
                                 key=f"o_plan_{plan.numero}"),
                ))
            if st.form_submit_button("Guardar temario"):
                def aplicar():
                    nuevo = Temario(
                        titulo=titulo, descripcion=descripcion, objetivos=lineas(objetivos),
                        lecciones=[
                            LeccionPlan(numero=n, titulo=tt, objetivos=lineas(oo),
                                        normas=viejo.normas)
                            for (n, tt, oo), viejo in zip(planes, t.lecciones, strict=True)
                        ],
                        descripcion_portada=t.descripcion_portada,
                        sin_cubrir=t.sin_cubrir,
                    )
                    regen.editar_temario(curso, carpeta, nuevo)
                guardar_edicion("temario", aplicar)
    else:
        st.markdown(f"**{t.titulo}**")
        st.write(t.descripcion)
        st.markdown("**Objetivos del curso**\n" + "\n".join(f"- {o}" for o in t.objetivos))
        for plan in t.lecciones:
            st.markdown(f"**Lección {plan.numero}. {plan.titulo}**\n"
                        + "\n".join(f"- {o}" for o in plan.objetivos))


def pieza_imagenes(pieza: str, titulo: str) -> None:
    n = 0 if pieza == "portada.imagen" else int(pieza.removeprefix("leccion_").split(".")[0])
    imagenes = curso.imagenes_leccion(n) if n else [curso.imagen("portada")]
    cabecera(pieza, titulo)
    editando = botones(pieza)
    st.caption("Fíjate en lo que se ve hacer: los modelos de imagen fallan sobre todo en "
               "posturas, señales y equipos de protección.")
    columnas = st.columns(1 if len(imagenes) == 1 else 2)
    for i, info in enumerate(imagenes):
        with columnas[i % len(columnas)]:
            st.image(str(dentro_del_curso(carpeta, info.archivo)))
            seccion = info.pieza.partition("_seccion_")[2]
            if seccion:
                leccion = next(x for x in curso.lecciones if x.numero == n)
                st.caption(f"Sección {seccion}. {leccion.secciones[int(seccion) - 1].titulo}")
            elif n:
                st.caption("Imagen de la lección")
            if editando:
                with st.form(f"form_{info.pieza}"):
                    descripcion = st.text_area(
                        "Descripción para el modelo de imagen (en inglés)",
                        regen.descripcion_imagen(curso, info.pieza), height=140,
                    )
                    if st.form_submit_button("Guardar y rehacer solo esta"):
                        rehacer_una_imagen(pieza, info.pieza, descripcion)


def rehacer_una_imagen(pieza: str, imagen: str, descripcion: str) -> None:
    registro = registro_de(carpeta)
    try:
        with st.spinner("Generando la imagen..."):
            regen.editar_descripcion_imagen(curso, carpeta, imagen, descripcion)
            regen.regenerar_imagen(
                curso, imagen, carpeta, registro, crear_proveedores(ajustes, simulado)
            )
    except Exception as e:  # noqa: BLE001 - quien revisa tiene que ver qué ha fallado
        st.error(f"No se ha podido generar la imagen: {error_visible(e)}")
        return
    finally:
        guardar_informe(registro, datos_precios)
    registrar_cambio(revision, pieza, curso, "regenerada")
    cerrar_edicion(pieza)
    guardar_y_recargar()


def pieza_practica(p: Practica) -> None:
    pieza = f"leccion_{p.numero}.practica"
    cabecera(pieza, "Práctica")
    if botones(pieza, con_indicaciones=True):
        with st.form(f"form_{pieza}"):
            situacion = st.text_area("Situación", p.caso.situacion, key=f"cs_{pieza}")
            pregunta = st.text_input("Pregunta", p.caso.pregunta, key=f"cp_{pieza}")
            decisiones = []
            for i, d in enumerate(p.caso.decisiones):
                decisiones.append((
                    st.text_input(f"Decisión {i + 1}", d.texto, key=f"dt_{pieza}_{i}"),
                    st.text_area("Qué pasa después", d.consecuencia, key=f"dc_{pieza}_{i}"),
                ))
            adecuada = st.radio(
                "La adecuada", [0, 1, 2], horizontal=True, key=f"da_{pieza}",
                index=next(i for i, d in enumerate(p.caso.decisiones) if d.adecuada),
                format_func=lambda i: f"Decisión {i + 1}",
            )
            listas = {
                campo: st.text_area(f"{nombre} (una por línea)", "\n".join(getattr(p, campo)),
                                    key=f"{campo}_{pieza}")
                for campo, nombre in (
                    ("haz", "Haz"), ("no_hagas", "No hagas"), ("lista", "En tu puesto"),
                    ("pregunta_en_tu_centro", "Pregunta en tu centro"),
                )
            }
            terminos = st.text_area(
                "Palabras del oficio (una por línea, con dos puntos)",
                "\n".join(f"{t.termino}: {t.definicion}" for t in p.terminos),
                key=f"te_{pieza}",
            )
            if st.form_submit_button("Guardar práctica"):
                def aplicar():
                    pares = [x.partition(":") for x in lineas(terminos)]
                    nueva = Practica(
                        numero=p.numero,
                        caso=Caso(situacion=situacion, pregunta=pregunta, decisiones=[
                            Decision(texto=t, consecuencia=c, adecuada=i == adecuada)
                            for i, (t, c) in enumerate(decisiones)
                        ]),
                        terminos=[Termino(termino=a.strip(), definicion=b.strip())
                                  for a, _, b in pares],
                        **{k: lineas(v) for k, v in listas.items()},
                    )
                    regen.editar_practica(curso, carpeta, nueva)
                guardar_edicion(pieza, aplicar)
        return
    st.markdown(f"**Caso.** {p.caso.situacion}\n\n**{p.caso.pregunta}**")
    for d in p.caso.decisiones:
        with st.container(border=True):
            st.markdown(f"**{d.texto}**" + (" · :green[La adecuada]" if d.adecuada else ""))
            st.write(d.consecuencia)
    izquierda, derecha = st.columns(2)
    izquierda.markdown("**Haz**\n" + "\n".join(f"- {x}" for x in p.haz))
    derecha.markdown("**No hagas**\n" + "\n".join(f"- {x}" for x in p.no_hagas))
    izquierda.markdown("**En tu puesto**\n" + "\n".join(f"- {x}" for x in p.lista))
    derecha.markdown("**Pregunta en tu centro**\n"
                     + "\n".join(f"- {x}" for x in p.pregunta_en_tu_centro))
    st.markdown("**Palabras del oficio**\n"
                + "\n".join(f"- **{t.termino}**: {t.definicion}" for t in p.terminos))


def pieza_leccion(x: Leccion) -> None:
    pieza = f"leccion_{x.numero}.texto"
    cabecera(pieza, f"Texto ({x.palabras} palabras)")
    if botones(pieza, con_indicaciones=True):
        with st.form(f"form_{pieza}"):
            titulo = st.text_input("Título", x.titulo)
            secciones = []
            for i, s in enumerate(x.secciones):
                st.markdown(f"**Sección {i + 1}**")
                secciones.append((
                    st.text_input("Título", s.titulo, key=f"st_{pieza}_{i}"),
                    st.text_area("Texto (se narra)", s.texto, height=160,
                                 key=f"sx_{pieza}_{i}"),
                    st.text_area("Puntos clave (uno por línea, 90 caracteres como mucho)",
                                 "\n".join(s.puntos_clave), key=f"sp_{pieza}_{i}"),
                ))
            if st.form_submit_button("Guardar lección"):
                def aplicar():
                    nueva = Leccion(
                        numero=x.numero, titulo=titulo,
                        # La descripción de cada imagen se edita con las imágenes
                        secciones=[
                            Seccion(titulo=a, texto=b, puntos_clave=lineas(c),
                                    descripcion_imagen=vieja.descripcion_imagen,
                                    normas=vieja.normas)
                            for (a, b, c), vieja in zip(secciones, x.secciones, strict=True)
                        ],
                        descripcion_imagen=x.descripcion_imagen,
                    )
                    regen.editar_leccion(curso, carpeta, nueva)
                guardar_edicion(pieza, aplicar)
    else:
        for s in x.secciones:
            normas = curso.normas_de(s.normas)
            # Al lado, el párrafo del documento del que sale
            texto, original = st.columns([3, 2]) if normas else (st.container(), None)
            with texto:
                st.markdown(f"**{s.titulo}**")
                st.write(s.texto)
                st.caption("En la diapositiva: " + " · ".join(s.puntos_clave))
            for n in normas:
                with original:
                    ver_original(n)


def pieza_test(t: Test) -> None:
    pieza = f"leccion_{t.numero}.test"
    cabecera(pieza, "Test de evaluación")
    if botones(pieza, con_indicaciones=True):
        with st.form(f"form_{pieza}"):
            preguntas = []
            for i, p in enumerate(t.preguntas):
                st.markdown(f"**Pregunta {i + 1}**")
                enunciado = st.text_area("Enunciado", p.enunciado, key=f"pe_{pieza}_{i}")
                opciones = [
                    st.text_input(f"Opción {j + 1}", o, key=f"po_{pieza}_{i}_{j}")
                    for j, o in enumerate(p.opciones)
                ]
                correcta = st.radio(
                    "Correcta", [0, 1, 2, 3], index=p.correcta, horizontal=True,
                    format_func=lambda j: f"Opción {j + 1}", key=f"pc_{pieza}_{i}",
                )
                explicacion = st.text_area("Explicación", p.explicacion, key=f"px_{pieza}_{i}")
                preguntas.append((enunciado, opciones, correcta, explicacion))
            if st.form_submit_button("Guardar test"):
                def aplicar():
                    nuevo = Test(numero=t.numero, preguntas=[
                        Pregunta(enunciado=a, opciones=b, correcta=c, explicacion=d,
                                 seccion=vieja.seccion, norma=vieja.norma)
                        for (a, b, c, d), vieja in zip(preguntas, t.preguntas, strict=True)
                    ])
                    regen.editar_test(curso, carpeta, nuevo)
                guardar_edicion(pieza, aplicar)
    else:
        prueba = prueba_vigente(curso, t.numero)
        if prueba is None:
            if curso.prueba_test(t.numero) is not None:
                st.info("El test ha cambiado desde la última vez que otro modelo lo respondió.")
            else:
                st.info("Ningún otro modelo ha respondido todavía este test.")
            if st.button("Darle el test a otro modelo", key=f"probar_{pieza}"):
                ejecutar_prueba_test(t.numero)
        else:
            total = len(t.preguntas)
            st.caption(
                f"Prueba con {prueba.modelo}: sin leer la lección acierta "
                f"{aciertos(t, prueba.sin_leccion)} de {total}; con la lección, "
                f"{aciertos(t, prueba.con_leccion)} de {total}."
            )
            if todo_se_acierta_sin_leccion(t, prueba):
                st.warning(AVISO_TEST_SIN_LECCION[0].upper() + AVISO_TEST_SIN_LECCION[1:] + ".")
        avisar_de_los_tests()
        for i, p in enumerate(t.preguntas):
            st.markdown(f"**{i + 1}. {p.enunciado}**")
            st.markdown("\n".join(
                f"- {'**' + o + '** (correcta)' if j == p.correcta else o}"
                for j, o in enumerate(p.opciones)
            ))
            st.caption(p.explicacion)
            for n in curso.normas_de([p.norma]):
                ver_original(n)
            for aviso in avisos_pregunta(t, i, prueba):
                st.warning(aviso[0].upper() + aviso[1:] + ".")


def avisar_de_los_tests() -> None:
    """El patrón de longitudes es de todo el curso: sale en cada test y antes de exportar."""
    for aviso in avisos_curso(curso.tests):
        st.warning(f"Mirando todos los tests: {aviso}.")


def pieza_voz(n: int) -> None:
    audio = next((a for a in curso.audios if a.numero == n), None)
    if audio is None:
        return
    pieza = f"leccion_{n}.voz"
    cabecera(pieza, f"Narración ({audio.duracion_s / 60:.1f} min, voz {audio.voz})")
    botones(pieza, editable=False)
    st.audio(str(dentro_del_curso(carpeta, audio.archivo)))
    leccion = next(x for x in curso.lecciones if x.numero == n)
    with st.expander("Lo que tiene que decir", expanded=True):
        st.write(leccion.texto)


def pieza_video(n: int) -> None:
    relativa = f"leccion_{n}/video_leccion_{n}.mp4"
    if relativa not in curso.videos:
        return
    pieza = f"leccion_{n}.video"
    cabecera(pieza, "Vídeo")
    botones(pieza, editable=False)
    if not revision.de(pieza).desactualizada:
        audio = next((a for a in curso.audios if a.numero == n), None)
        leccion = next(x for x in curso.lecciones if x.numero == n)
        st.video(
            str(carpeta / relativa),
            subtitles=webvtt(frases_leccion(audio, leccion, curso.temario)) if audio else None,
        )
    else:
        st.caption("El vídeo no se enseña hasta regenerarlo: no corresponde al curso actual.")


def mostrar_pieza(pieza: str) -> None:
    if pieza == "normas":
        return pieza_normas()
    if pieza == "temario":
        pieza_temario()
        return avisar_de_las_normas()
    if pieza == "portada.imagen":
        return pieza_imagenes(pieza, "Imagen de portada")
    n_texto, tipo = pieza.removeprefix("leccion_").split(".")
    n = int(n_texto)
    leccion = next(x for x in curso.lecciones if x.numero == n)
    st.caption(f"Lección {n}. {leccion.titulo}")
    if tipo == "texto":
        pieza_leccion(leccion)
        avisar_de_las_normas(n)
    elif tipo == "practica":
        pieza_practica(curso.practica(n))
    elif tipo == "test":
        pieza_test(next(t for t in curso.tests if t.numero == n))
        avisar_de_las_normas(n)
    elif tipo == "imagen":
        pieza_imagenes(pieza, "Imágenes de la lección")
    elif tipo == "voz":
        pieza_voz(n)
    else:
        pieza_video(n)


# --- Barra lateral: piezas y cronómetro ------------------------------------------------

if destino_pieza := st.session_state.pop("ir_a", None):
    st.session_state["pieza"] = destino_pieza
if st.session_state.get("pieza") not in piezas or st.session_state.get("de_curso") != carpeta:
    st.session_state["pieza"] = next(
        (p for p in piezas if revision.de(p).estado != "aprobada"), piezas[0]
    )
    st.session_state["de_curso"] = carpeta


def ir_a(pieza: str) -> None:
    st.session_state["ir_a"] = pieza


with st.sidebar:
    grupo_anterior = ""
    for p in piezas:
        grupo = f"Lección {p[8]}" if p.startswith("leccion_") else "Curso"
        if grupo != grupo_anterior:
            st.caption(grupo)
            grupo_anterior = grupo
        e = revision.de(p)
        icono = (
            ":material/sync_problem:" if e.desactualizada
            else ":material/check_circle:" if e.estado == "aprobada"
            else ":material/radio_button_unchecked:"
        )
        nombre = NOMBRES[p.split(".")[1]] if p.startswith("leccion_") else nombre_pieza(p)
        st.button(
            nombre, key=f"ir_{p}", icon=icono, width="stretch", on_click=ir_a, args=(p,),
            type="secondary" if p == st.session_state["pieza"] else "tertiary",
        )


# --- Página ---------------------------------------------------------------------------

st.title(curso.temario.titulo if curso.temario else curso.tema)
r = resumen(revision, curso)
total = informe["total"]
st.progress(
    r["aprobadas"] / r["total"] if r["total"] else 0.0,
    text=f"{r['aprobadas']} de {r['total']} piezas aprobadas"
    + (f", {r['desactualizadas']} por regenerar" if r["desactualizadas"] else ""),
)
if aviso := st.session_state.pop("aviso_global", None):
    st.info(aviso)

revisar, publicar, observar = st.tabs(["Revisar", "Ver y exportar", "Observabilidad"])

with revisar:
    cronometro()
    if r["aprobadas"] == r["total"]:
        st.success("Está todo aprobado. Ya puedes exportar el curso.")
    mostrar_pieza(st.session_state["pieza"])

with publicar:
    from minicursos.exportar import NadaQueExportar, exportar, vista_previa

    st.subheader("Ver el curso como lo verá el alumno")
    st.write("Abre una vista previa con todo lo que hay, aprobado o no, marcada como borrador.")
    if st.button("Abrir la vista previa", key="vista_previa", icon=":material/open_in_new:"):
        import webbrowser

        try:
            pagina = vista_previa(curso, carpeta)
        except (NadaQueExportar, OSError) as e:
            st.error(error_visible(e))
        else:
            webbrowser.open(pagina.resolve().as_uri())
            st.caption(f"Si no se ha abierto, está en {pagina}")

    st.subheader("Exportar lo aprobado")
    st.write("Web, preguntas para Moodle y paquete SCORM 1.2. Lo pendiente o desactualizado "
             "se queda fuera.")
    avisar_de_los_tests()
    if st.button("Exportar", key="exportar", type="primary"):
        try:
            hecho = exportar(curso, carpeta, revision)
        except NadaQueExportar as e:
            st.error(str(e))
        else:
            st.success(
                f"Exportadas las lecciones {', '.join(map(str, hecho.lecciones))} en "
                f"{hecho.carpeta}. Preguntas para Moodle: {hecho.preguntas_moodle}."
            )
            if hecho.omitidas:
                st.warning("Se han quedado fuera: " + ", ".join(hecho.omitidas))
            st.download_button(
                "Descargar el paquete SCORM 1.2", hecho.scorm.read_bytes(),
                file_name=hecho.scorm.name, mime="application/zip",
            )
            if hecho.moodle:
                st.download_button(
                    "Descargar las preguntas para Moodle (XML)", hecho.moodle.read_bytes(),
                    file_name=hecho.moodle.name, mime="application/xml",
                )

with observar:
    llamadas = registro_de(carpeta).leer()
    vueltas = ejecuciones(llamadas)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Coste acumulado", f"{total['coste_eur']:.4f} €")
    c2.metric("Llamadas", total["llamadas"])
    c3.metric("Fallidas", total["errores"])
    c4.metric("Revisión", f"{revision.minutos:.0f} min")
    for alerta in alertas(llamadas):
        st.warning(alerta)
    if vueltas:
        elegida = st.selectbox(
            "Ejecución", range(len(vueltas)),
            index=max(range(len(vueltas)), key=lambda i: len(vueltas[i].llamadas)),
            format_func=lambda i: (
                f"{vueltas[i].inicio.astimezone():%d/%m/%Y %H:%M} · "
                f"{len(vueltas[i].llamadas)} llamadas · {vueltas[i].reloj_s:.0f} s"
            ),
        )
        v = vueltas[elegida]
        st.write(
            f"{v.reloj_s:.0f} s de reloj para {v.suma_s:.0f} s de trabajo: "
            f"{v.paralelismo:.1f} llamadas a la vez de media. {v.coste_eur:.5f} €."
        )
        if cuellos := cuellos_de_botella(v):
            st.write("Lo que hizo esperar a todo lo demás: "
                     + ", ".join(f"**{p}** ({s:.0f} s)" for p, s in cuellos) + ".")
        # st.html quita los SVG; como imagen sí pasa
        st.image(cascada_svg(v), width="stretch")
    st.markdown("**Por modelo**")
    st.dataframe(
        [{"modelo": m.modelo, "llamadas": m.llamadas, "fallos": m.errores,
          "reintentos": m.reintentos, "p50 (s)": m.p50_s, "p95 (s)": m.p95_s,
          "coste €": m.coste_eur} for m in por_modelo(llamadas)],
        hide_index=True,
    )
    st.markdown("**Por pieza**")
    st.dataframe(
        [{"pieza": k, "coste €": round(v["coste_eur"], 6), "segundos": v["segundos"],
          "llamadas": v["llamadas"], "fallos": v["errores"],
          "tokens entrada": v["tokens_entrada"], "tokens salida": v["tokens_salida"],
          "caracteres": v["caracteres"], "neuronas": v["neuronas"]}
         for k, v in informe["por_pieza"].items()],
        hide_index=True,
    )
    st.caption(informe["nota_cloudflare"])
    st.caption(f"Cambio: {informe['cambio_usd_por_eur']} USD por euro, {informe['fuente_cambio']}")
    with st.expander("Todas las llamadas"):
        st.dataframe([x.model_dump(mode="json") for x in llamadas], hide_index=True)
