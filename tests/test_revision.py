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
    aprobadas,
    aprobar,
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
    assert piezas[2:7] == [
        "leccion_1.texto", "leccion_1.test", "leccion_1.imagen", "leccion_1.voz",
        "leccion_1.video",
    ]
    assert len(piezas) == 2 + 3 * 5


def test_dependencias(curso):
    c, _ = curso
    assert dependencias("leccion_2.texto", c) == (
        ["leccion_2.voz", "leccion_2.video"], ["leccion_2.test"]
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
        aprobar(revision, pieza)

    desactualizadas = registrar_cambio(revision, "leccion_1.texto", c, "editada")

    assert desactualizadas == ["leccion_1.voz", "leccion_1.video"]
    assert revision.de("leccion_1.texto").estado == "pendiente"
    assert revision.de("leccion_1.texto").editada_a_mano
    assert revision.de("leccion_1.voz").desactualizada
    test = revision.de("leccion_1.test")
    assert test.estado == "pendiente" and not test.desactualizada and test.aviso
    # Lo de otras lecciones no se toca
    assert revision.de("leccion_2.voz").estado == "aprobada"
    assert resumen(revision, c) == {"total": 17, "aprobadas": 13, "desactualizadas": 2}

    with pytest.raises(NoSePuedeAprobar):
        aprobar(revision, "leccion_1.voz")
    # Al regenerar la voz deja de estar desactualizada, y el vídeo sigue pendiente
    registrar_cambio(revision, "leccion_1.voz", c, "regenerada")
    aprobar(revision, "leccion_1.voz")
    assert revision.de("leccion_1.video").desactualizada


def test_la_revision_se_guarda_y_se_carga(curso):
    c, carpeta = curso
    revision = cargar_revision(carpeta)
    aprobar(revision, "temario")
    guardar_revision(revision, carpeta)
    assert aprobadas(cargar_revision(carpeta), c) == ["temario"]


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
    for pieza in ("leccion_2.texto", "leccion_2.test", "leccion_2.imagen", "leccion_2.voz",
                  "portada.imagen"):
        regenerar(pieza, c, carpeta, registro, proveedores, indicaciones="Más ejemplos")
    piezas = [x.pieza for x in registro.leer()[antes:]]
    assert "leccion_2.texto" in piezas and "leccion_2.test" in piezas
    assert piezas.count("leccion_2.voz") == 5  # una por diapositiva
    assert "portada.imagen" in piezas
    guardado = cargar_curso(carpeta)
    assert [x.numero for x in guardado.audios] == [1, 2, 3]
    assert len(guardado.imagenes) == 4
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
