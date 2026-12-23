from datetime import timedelta

import pytest

from minicursos.generacion.curso import cargar_curso, generar_texto_curso
from minicursos.generacion.imagenes import generar_imagenes_curso
from minicursos.generacion.regenerar import (
    NoRegenerable,
    editar_leccion,
    regenerar,
)
from minicursos.generacion.voz import generar_voz_curso
from minicursos.proveedores import curso_falso
from minicursos.proveedores.fabrica import Proveedores
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, VozSimulada
from minicursos.revision import (
    NoSePuedeAprobar,
    Revision,
    aprobacion_vigente,
    aprobar,
    caducar_aprobaciones,
    cargar_revision,
    dependencias,
    guardar_revision,
    piezas_del_curso,
    registrar_cambio,
    resumen,
)


@pytest.fixture
def proveedores():
    texto = TextoSimulado(curso_falso.responder)
    return Proveedores(
        texto=texto, texto_test=texto, revisor=texto, imagen=ImagenSimulada(), voz=VozSimulada()
    )


@pytest.fixture
def curso(tmp_path, registro, proveedores):
    carpeta = tmp_path / "curso"
    carpeta.mkdir(exist_ok=True)
    c = generar_texto_curso(
        "Tema de prueba", "operarios", carpeta, registro, proveedores.texto, proveedores.texto
    )
    c = generar_voz_curso(c, carpeta, registro, proveedores.voz)
    c = generar_imagenes_curso(c, carpeta, registro, proveedores.imagen)
    # Sin ffmpeg no hay vídeos; para la lógica basta con apuntarlos
    c.videos = [f"leccion_{n}/video_leccion_{n}.mp4" for n in (1, 2, 3)]
    return c, carpeta


def test_piezas_del_curso_en_orden(curso):
    c, _ = curso
    piezas = piezas_del_curso(c)
    assert piezas[:2] == ["temario", "portada.imagen"]
    assert piezas[2:8] == [
        "leccion_1.texto", "leccion_1.practica", "leccion_1.test", "leccion_1.imagen",
        "leccion_1.voz", "leccion_1.video",
    ]
    assert len(piezas) == 2 + 3 * 6


def test_dependencias(curso):
    c, _ = curso
    assert dependencias("leccion_2.texto", c) == (
        ["leccion_2.voz", "leccion_2.video"],
        ["leccion_2.practica", "leccion_2.test", "leccion_2.imagen"],
    )
    assert dependencias("leccion_1.imagen", c) == (["leccion_1.video"], [])
    assert dependencias("leccion_3.voz", c) == (["leccion_3.video"], [])
    assert dependencias("portada.imagen", c) == ([], [])
    assert dependencias("leccion_1.test", c) == ([], [])
    regenerar_temario, _ = dependencias("temario", c)
    assert len(regenerar_temario) == 6


def test_cambiar_el_texto_desactualiza_voz_y_video_y_avisa_al_test(curso):
    c, carpeta = curso
    revision = cargar_revision(carpeta)
    for pieza in piezas_del_curso(c):
        aprobar(revision, pieza, c, carpeta)

    desactualizadas = registrar_cambio(revision, "leccion_1.texto", c, "editada")

    assert desactualizadas == ["leccion_1.voz", "leccion_1.video"]
    assert revision.de("leccion_1.texto").estado == "pendiente"
    assert revision.de("leccion_1.texto").editada_a_mano
    assert revision.de("leccion_1.voz").desactualizada
    test = revision.de("leccion_1.test")
    assert test.estado == "pendiente" and not test.desactualizada and test.aviso
    # Lo de otras lecciones no se toca
    assert revision.de("leccion_2.voz").estado == "aprobada"
    assert resumen(revision, c) == {"total": 20, "aprobadas": 14, "desactualizadas": 2}

    with pytest.raises(NoSePuedeAprobar):
        aprobar(revision, "leccion_1.voz", c, carpeta)
    # Al regenerar la voz deja de estar desactualizada, y el vídeo sigue pendiente
    registrar_cambio(revision, "leccion_1.voz", c, "regenerada")
    aprobar(revision, "leccion_1.voz", c, carpeta)
    assert revision.de("leccion_1.video").desactualizada


def test_la_revision_se_guarda_y_se_carga(curso):
    c, carpeta = curso
    revision = cargar_revision(carpeta)
    aprobar(revision, "temario", c, carpeta)
    guardar_revision(revision, carpeta)
    guardada = cargar_revision(carpeta)
    assert [p for p, e in guardada.piezas.items() if e.estado == "aprobada"] == ["temario"]


def test_edicion_que_no_valida_no_se_guarda(curso):
    c, carpeta = curso
    leccion = c.lecciones[0]
    corta = leccion.model_copy(deep=True)
    corta.secciones[0].texto = "Demasiado corto."
    corta.secciones = corta.secciones[:3]
    with pytest.raises(ValueError):
        editar_leccion(c, carpeta, corta)
    assert cargar_curso(carpeta).lecciones[0] == leccion


def test_regenerar_cada_tipo_de_pieza(curso, registro, proveedores):
    c, carpeta = curso
    antes = len(registro.leer())
    for pieza in ("leccion_2.texto", "leccion_2.practica", "leccion_2.test",
                  "leccion_2.imagen", "leccion_2.voz", "portada.imagen"):
        regenerar(pieza, c, carpeta, registro, proveedores, indicaciones="Más ejemplos")
    piezas = [x.pieza for x in registro.leer()[antes:]]
    assert "leccion_2.texto" in piezas and "leccion_2.test" in piezas
    assert piezas.count("leccion_2.voz") == 5  # una por diapositiva
    assert "portada.imagen" in piezas
    guardado = cargar_curso(carpeta)
    assert [x.numero for x in guardado.audios] == [1, 2, 3]
    assert len(guardado.imagenes) == 16  # portada, y 1 + 4 secciones por lección
    with pytest.raises(NoRegenerable):
        regenerar("temario", c, carpeta, registro, proveedores)


def test_las_indicaciones_llegan_al_modelo(curso, registro):
    c, carpeta = curso
    vistos = []

    def responder(sistema, mensaje, esquema):
        vistos.append(mensaje)
        return curso_falso.responder(sistema, mensaje, esquema)

    texto = TextoSimulado(responder)
    p = Proveedores(
        texto=texto, texto_test=texto, revisor=texto, imagen=ImagenSimulada(), voz=VozSimulada()
    )
    regenerar("leccion_1.texto", c, carpeta, registro, p, indicaciones="Frases más cortas")
    assert "Frases más cortas" in vistos[-1]


def test_la_aprobacion_vale_para_ese_contenido(curso):
    c, carpeta = curso
    revision = cargar_revision(carpeta)
    aprobar(revision, "leccion_1.texto", c, carpeta)
    aprobar(revision, "leccion_1.imagen", c, carpeta)
    assert aprobacion_vigente(revision, c, carpeta, "leccion_1.texto")
    # Alguien toca el curso y una imagen sin pasar por la app
    c.lecciones[0].secciones[0].texto += " Y esto no lo ha leído nadie."
    (carpeta / c.imagenes_leccion(1)[2].archivo).write_bytes(b"otra imagen")
    assert caducar_aprobaciones(revision, c, carpeta) == ["leccion_1.texto", "leccion_1.imagen"]
    assert revision.de("leccion_1.texto").estado == "pendiente"


def test_un_video_con_la_voz_vieja_no_se_puede_aprobar(curso):
    c, carpeta = curso
    revision = cargar_revision(carpeta)
    registrar_cambio(revision, "leccion_1.texto", c, "editada")
    registrar_cambio(revision, "leccion_1.video", c, "regenerada")
    with pytest.raises(NoSePuedeAprobar):
        aprobar(revision, "leccion_1.video", c, carpeta)


def test_si_falla_la_prueba_el_test_nuevo_queda_pendiente_de_probar(curso, registro):
    c, carpeta = curso
    texto = TextoSimulado(curso_falso.responder)
    p = Proveedores(
        texto=texto, texto_test=texto, revisor=TextoSimulado(fallos_iniciales=9),
        imagen=ImagenSimulada(), voz=VozSimulada(),
    )
    # No lanza: el test ya ha cambiado y la app tiene que poder apuntarlo
    regenerar("leccion_1.test", c, carpeta, registro, p)
    assert c.prueba_test(1) is None


def test_cronometro(curso):
    revision = Revision()
    revision.empezar_sesion()
    revision.empezar_sesion()
    assert len(revision.sesiones) == 1
    revision.sesiones[0].inicio -= timedelta(minutes=12)
    revision.terminar_sesion()
    assert revision.sesion_abierta is None
    assert revision.minutos == pytest.approx(12, abs=0.1)
