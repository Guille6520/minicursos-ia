import json
import zipfile
from xml.etree import ElementTree as ET

import pytest

from minicursos.exportar import NadaQueExportar, exportar
from minicursos.generacion.curso import generar_texto_curso
from minicursos.generacion.imagenes import generar_imagenes_curso
from minicursos.generacion.voz import generar_voz_curso
from minicursos.proveedores import curso_falso
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, VozSimulada
from minicursos.revision import Revision, aprobar, piezas_del_curso, registrar_cambio


@pytest.fixture
def curso(tmp_path, registro):
    carpeta = tmp_path / "curso"
    carpeta.mkdir(exist_ok=True)
    texto = TextoSimulado(curso_falso.responder)
    c = generar_texto_curso("Tema de prueba", "operarios", carpeta, registro, texto, texto)
    c = generar_voz_curso(c, carpeta, registro, VozSimulada())
    c = generar_imagenes_curso(c, carpeta, registro, ImagenSimulada())
    return c, carpeta


def aprobar_todo(c) -> Revision:
    revision = Revision()
    for pieza in piezas_del_curso(c):
        aprobar(revision, pieza)
    return revision


def test_sin_temario_aprobado_no_se_exporta(curso):
    c, carpeta = curso
    with pytest.raises(NadaQueExportar):
        exportar(c, carpeta, Revision())


def test_exporta_todo_lo_aprobado(curso):
    c, carpeta = curso
    r = exportar(c, carpeta, aprobar_todo(c))
    assert r.lecciones == [1, 2, 3]
    assert r.omitidas == []
    assert r.preguntas_moodle == 15
    indice = (r.carpeta / "index.html").read_text(encoding="utf-8")
    assert c.temario.titulo in indice and "recursos/portada_imagen.jpg" in indice
    leccion = (r.carpeta / "leccion_2.html").read_text(encoding="utf-8")
    assert 'class="test"' in leccion and "Lección siguiente" in leccion
    # Sin vídeo aprobado (este curso no tiene) se ofrece la narración
    assert "<audio" in leccion and "<video" not in leccion
    soluciones = leccion.split('id="soluciones">')[1].split("</script>")[0]
    assert json.loads(soluciones) == [p.correcta for p in c.tests[1].preguntas]


def test_lo_pendiente_se_queda_fuera(curso):
    c, carpeta = curso
    revision = aprobar_todo(c)
    # Edito el texto de la lección 2: su voz queda desactualizada y su test pendiente
    registrar_cambio(revision, "leccion_2.texto", c, "editada")
    aprobar(revision, "leccion_2.texto")
    r = exportar(c, carpeta, revision)
    assert r.lecciones == [1, 2, 3]
    assert set(r.omitidas) == {"leccion_2.voz", "leccion_2.test"}
    leccion = (r.carpeta / "leccion_2.html").read_text(encoding="utf-8")
    assert "<audio" not in leccion and 'class="test"' not in leccion
    assert r.preguntas_moodle == 10
    assert not (r.carpeta / "recursos" / "leccion_2_voz.mp3").exists()


def test_leccion_sin_texto_aprobado_no_sale(curso):
    c, carpeta = curso
    revision = aprobar_todo(c)
    revision.de("leccion_3.texto").estado = "pendiente"
    r = exportar(c, carpeta, revision)
    assert r.lecciones == [1, 2]
    assert not (r.carpeta / "leccion_3.html").exists()
    assert "Lección siguiente" not in (r.carpeta / "leccion_2.html").read_text(encoding="utf-8")


def test_moodle_xml_valido(curso):
    c, carpeta = curso
    r = exportar(c, carpeta, aprobar_todo(c))
    raiz = ET.parse(r.moodle).getroot()
    preguntas = raiz.findall("question[@type='multichoice']")
    assert len(preguntas) == 15
    assert len(raiz.findall("question[@type='category']")) == 3
    for q in preguntas:
        fracciones = [a.get("fraction") for a in q.findall("answer")]
        assert sorted(fracciones) == ["0", "0", "0", "100"]


def test_paquete_scorm(curso):
    c, carpeta = curso
    r = exportar(c, carpeta, aprobar_todo(c))
    with zipfile.ZipFile(r.scorm) as z:
        nombres = set(z.namelist())
        manifiesto = ET.fromstring(z.read("imsmanifest.xml"))
    assert {"imsmanifest.xml", "index.html", "leccion_1.html", "curso.js"} <= nombres
    ns = {"m": "http://www.imsproject.org/xsd/imscp_rootv1p1p2",
          "adlcp": "http://www.adlnet.org/xsd/adlcp_rootv1p2"}
    assert manifiesto.find("m:metadata/m:schemaversion", ns).text == "1.2"
    items = manifiesto.findall("m:organizations/m:organization/m:item", ns)
    assert len(items) == 3
    scos = [x for x in manifiesto.findall("m:resources/m:resource", ns)
            if x.get("{http://www.adlnet.org/xsd/adlcp_rootv1p2}scormtype") == "sco"]
    assert [x.get("href") for x in scos] == ["leccion_1.html", "leccion_2.html",
                                             "leccion_3.html"]
    # Todo lo que cita el manifiesto está dentro del zip
    for archivo in manifiesto.iter("{http://www.imsproject.org/xsd/imscp_rootv1p1p2}file"):
        assert archivo.get("href") in nombres
