"""App de revisión: veo cada pieza del curso y la apruebo, la edito o la regenero.

Se arranca con `uv run minicursos revisar` (o `streamlit run src/minicursos/app.py`).
Todo lo que se decide aquí queda en revision.json, dentro de la carpeta del curso, y
lo que se regenera pasa por el mismo registro de coste que la generación inicial.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st
from pydantic import ValidationError

from minicursos.calidad import (
    AVISO_TEST_SIN_LECCION,
    aciertos,
    avisos_pregunta,
    todo_se_acierta_sin_leccion,
)
from minicursos.config import RAIZ, cargar_ajustes, cargar_precios
from minicursos.esquemas import Curso, Leccion, LeccionPlan, Pregunta, Seccion, Temario
from minicursos.esquemas import TestLeccion as Test
from minicursos.generacion import regenerar as regen
from minicursos.generacion.curso import cargar_curso, nombre_carpeta
from minicursos.generacion.prueba_test import prueba_vigente
from minicursos.precios import TablaPrecios
from minicursos.proveedores.fabrica import crear_proveedores
from minicursos.registro import Registro, construir_informe, guardar_informe
from minicursos.revision import (
    NoSePuedeAprobar,
    Revision,
    aprobar,
    cargar_revision,
    devolver_a_pendiente,
    guardar_revision,
    registrar_cambio,
    resumen,
)

st.set_page_config(page_title="Revisión de minicursos", layout="wide")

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
    return Registro(carpeta, tabla, ajustes.secretos())


# --- Barra lateral: elegir curso, modo y generar uno nuevo -------------------------

cursos = sorted(p.parent for p in base.glob("*/curso.json")) if base.exists() else []

with st.sidebar:
    st.header("Minicursos")
    hay_claves = bool(ajustes.anthropic_api_key and ajustes.cloudflare_api_token)
    simulado = st.toggle(
        "Modo simulado (sin red ni gasto)", value=not hay_claves, key="simulado",
        help="Genera con respuestas de prueba. Sirve para enseñar la app sin claves.",
    )
    if not hay_claves and not simulado:
        st.warning("Faltan claves en el .env: solo funcionará el modo simulado.")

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
            enviar = st.form_submit_button("Generar (unos 4 minutos)")
        if enviar:
            if len(tema.strip()) < 3 or len(publico.strip()) < 3:
                st.error("Pon un tema y un público.")
            else:
                from minicursos.generacion.completo import generar_curso_completo

                destino = base / nombre_carpeta(tema)
                if (destino / "curso.json").exists():
                    st.error(f"Ya hay un curso en {destino.name}; cambia el tema o bórralo.")
                else:
                    with st.status("Generando el curso...", expanded=True) as estado:
                        try:
                            registro = registro_de(destino)
                            generar_curso_completo(
                                tema.strip(), publico.strip(), destino, registro,
                                crear_proveedores(ajustes, simulado),
                                avisar=st.write,
                            )
                            guardar_informe(registro, datos_precios)
                            estado.update(label="Curso generado", state="complete")
                        except Exception as e:  # noqa: BLE001 - se enseña en la app
                            estado.update(label="La generación falló", state="error")
                            st.error(str(e))
                            st.stop()
                    st.session_state["curso_elegido"] = destino
                    st.rerun()

if carpeta is None:
    st.title("Revisión de minicursos")
    st.write("Genera un curso desde la barra lateral para empezar.")
    st.stop()

curso: Curso = cargar_curso(carpeta)
revision: Revision = cargar_revision(carpeta)
informe = construir_informe(registro_de(carpeta), datos_precios)


# --- Piezas: cabecera, botones y formularios ----------------------------------------

def cerrar_edicion(pieza: str) -> None:
    st.session_state.setdefault("cerrar_edicion", []).append(pieza)


def guardar_y_recargar() -> None:
    guardar_revision(revision, carpeta)
    st.rerun()


def ejecutar_regeneracion(pieza: str, indicaciones: str = "") -> None:
    registro = registro_de(carpeta)
    try:
        with st.spinner(f"Regenerando {pieza}..."):
            regen.regenerar(
                pieza, curso, carpeta, registro, crear_proveedores(ajustes, simulado),
                indicaciones,
            )
    except Exception as e:  # noqa: BLE001 - quien revisa tiene que ver qué ha fallado
        st.error(f"No se ha podido regenerar {pieza}: {e}")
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
        st.error(f"No se ha podido probar el test: {e}")
        guardar_informe(registro, datos_precios)
        return
    guardar_informe(registro, datos_precios)
    # La prueba no cambia el test, así que no toca su estado de revisión
    guardar_y_recargar()


def cabecera(pieza: str, titulo: str) -> None:
    e = revision.de(pieza)
    if e.desactualizada:
        etiqueta = ":red[Desactualizada]"
    elif e.estado == "aprobada":
        etiqueta = ":green[Aprobada]"
    else:
        etiqueta = ":orange[Pendiente]"
    st.markdown(f"#### {titulo} · {etiqueta}")
    detalles = []
    if e.editada_a_mano:
        detalles.append("editada a mano")
    if e.regeneraciones:
        veces = "1 vez" if e.regeneraciones == 1 else f"{e.regeneraciones} veces"
        detalles.append(f"regenerada {veces}")
    gasto = informe["por_pieza"].get(pieza)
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
        "Aprobar", key=f"aprobar_{pieza}", type="primary", disabled=e.desactualizada
    ):
        try:
            aprobar(revision, pieza)
            guardar_y_recargar()
        except NoSePuedeAprobar as error:
            st.error(str(error))
    editando = False
    if editable:
        editando = fila.toggle("Editar", key=f"editar_{pieza}")
    if pieza != "temario":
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
            f"Guardado. Hay que regenerar: {', '.join(desactualizadas)}"
        )
    guardar_y_recargar()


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
                            LeccionPlan(numero=n, titulo=tt, objetivos=lineas(oo))
                            for n, tt, oo in planes
                        ],
                        descripcion_portada=t.descripcion_portada,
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


def pieza_imagen(pieza_imagen: str, titulo: str) -> None:
    """pieza_imagen es "portada" o "leccion_N"."""
    pieza = f"{pieza_imagen}.imagen"
    info = curso.imagen(pieza_imagen)
    if info is None:
        return
    cabecera(pieza, titulo)
    editando = botones(pieza)
    izquierda, derecha = st.columns([1, 2])
    izquierda.image(str(carpeta / info.archivo))
    with derecha:
        if editando:
            with st.form(f"form_{pieza}"):
                descripcion = st.text_area(
                    "Descripción para el modelo de imagen (en inglés)",
                    regen.descripcion_imagen(curso, pieza_imagen), height=150,
                )
                if st.form_submit_button("Guardar y regenerar la imagen"):
                    regen.editar_descripcion_imagen(curso, carpeta, pieza_imagen, descripcion)
                    cerrar_edicion(pieza)
                    ejecutar_regeneracion(pieza)
        else:
            st.caption("Prompt enviado al modelo")
            st.write(info.prompt)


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
                        secciones=[Seccion(titulo=a, texto=b, puntos_clave=lineas(c))
                                   for a, b, c in secciones],
                        descripcion_imagen=x.descripcion_imagen,
                    )
                    regen.editar_leccion(curso, carpeta, nueva)
                guardar_edicion(pieza, aplicar)
    else:
        for s in x.secciones:
            st.markdown(f"**{s.titulo}**")
            st.write(s.texto)
            st.caption("En la diapositiva: " + " · ".join(s.puntos_clave))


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
                        Pregunta(enunciado=a, opciones=b, correcta=c, explicacion=d)
                        for a, b, c, d in preguntas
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
        for i, p in enumerate(t.preguntas):
            st.markdown(f"**{i + 1}. {p.enunciado}**")
            st.markdown("\n".join(
                f"- {'**' + o + '** (correcta)' if j == p.correcta else o}"
                for j, o in enumerate(p.opciones)
            ))
            st.caption(p.explicacion)
            for aviso in avisos_pregunta(t, i, prueba):
                st.warning(aviso[0].upper() + aviso[1:] + ".")


def pieza_voz(n: int) -> None:
    audio = next((a for a in curso.audios if a.numero == n), None)
    if audio is None:
        return
    pieza = f"leccion_{n}.voz"
    cabecera(pieza, f"Narración ({audio.duracion_s / 60:.1f} min, voz {audio.voz})")
    botones(pieza, editable=False)
    st.audio(str(carpeta / audio.archivo))


def pieza_video(n: int) -> None:
    relativa = f"leccion_{n}/video_leccion_{n}.mp4"
    if relativa not in curso.videos:
        return
    pieza = f"leccion_{n}.video"
    cabecera(pieza, "Vídeo")
    botones(pieza, editable=False)
    if not revision.de(pieza).desactualizada:
        izquierda, _ = st.columns([2, 1])
        izquierda.video(str(carpeta / relativa))
    else:
        st.caption("El vídeo no se enseña hasta regenerarlo: no corresponde al curso actual.")


# --- Página ---------------------------------------------------------------------------

st.title(curso.temario.titulo if curso.temario else curso.tema)
st.caption(f"Tema: {curso.tema} · Público: {curso.publico} · Carpeta: {carpeta.name}")

r = resumen(revision, curso)
total = informe["total"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Piezas aprobadas", f"{r['aprobadas']} de {r['total']}")
c2.metric("Por regenerar", r["desactualizadas"])
c3.metric("Coste acumulado", f"{total['coste_eur']:.4f} €")
c4.metric("Tiempo", f"{total['segundos'] / 60:.1f} min",
          help="Suma de lo que han tardado todas las llamadas y montajes")
st.progress(r["aprobadas"] / r["total"] if r["total"] else 0.0)

if aviso := st.session_state.pop("aviso_global", None):
    st.info(aviso)

with st.expander("Exportar lo aprobado (web, Moodle y SCORM 1.2)"):
    st.write("Solo sale lo aprobado. Lo pendiente o desactualizado se queda fuera.")
    if st.button("Exportar", key="exportar"):
        from minicursos.exportar import NadaQueExportar, exportar

        try:
            hecho = exportar(curso, carpeta, revision)
        except NadaQueExportar as e:
            st.error(str(e))
        else:
            st.success(
                f"Exportadas las lecciones {hecho.lecciones} en {hecho.carpeta}. "
                f"Preguntas para Moodle: {hecho.preguntas_moodle}."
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

pestanas = st.tabs(
    ["Temario y portada"] + [f"Lección {x.numero}" for x in curso.lecciones]
    + ["Coste y tiempo"]
)

with pestanas[0]:
    if curso.temario:
        pieza_temario()
        st.divider()
        pieza_imagen("portada", "Imagen de portada")

for pestana, leccion in zip(pestanas[1:-1], curso.lecciones, strict=True):
    with pestana:
        st.subheader(f"Lección {leccion.numero}. {leccion.titulo}")
        pieza_leccion(leccion)
        test = next((t for t in curso.tests if t.numero == leccion.numero), None)
        if test:
            st.divider()
            pieza_test(test)
        st.divider()
        pieza_imagen(f"leccion_{leccion.numero}", "Imagen de la lección")
        st.divider()
        pieza_voz(leccion.numero)
        st.divider()
        pieza_video(leccion.numero)

with pestanas[-1]:
    st.subheader("Coste y tiempo")
    st.write(
        f"{total['llamadas']} llamadas ({total['errores']} con error), "
        f"{total['tokens_entrada']} tokens de entrada y {total['tokens_salida']} de salida, "
        f"{total['caracteres']} caracteres de voz y {total['neuronas']:.0f} neuronas de "
        f"Cloudflare. Coste: {total['coste_usd']:.6f} USD = {total['coste_eur']:.6f} €."
    )
    st.caption(informe["nota_cloudflare"])
    st.caption(f"Cambio: {informe['cambio_usd_por_eur']} USD por euro, {informe['fuente_cambio']}")
    st.caption("Incluye las regeneraciones: es lo que ha costado el curso hasta ahora, "
               "no solo la primera generación.")

    def filas(grupo: dict) -> list[dict]:
        return [
            {"": k, "coste €": round(v["coste_eur"], 6), "segundos": v["segundos"],
             "llamadas": v["llamadas"], "errores": v["errores"],
             "tokens entrada": v["tokens_entrada"],
             "tokens salida": v["tokens_salida"], "caracteres": v["caracteres"],
             "neuronas": v["neuronas"]}
            for k, v in grupo.items()
        ]

    st.markdown("**Por operación**")
    st.dataframe(filas(informe["por_operacion"]), hide_index=True)
    st.markdown("**Por pieza**")
    st.dataframe(filas(informe["por_pieza"]), hide_index=True)
    with st.expander("Todas las llamadas"):
        st.dataframe(
            [x.model_dump(mode="json") for x in registro_de(carpeta).leer()], hide_index=True
        )
