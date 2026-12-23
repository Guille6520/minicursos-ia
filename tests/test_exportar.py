import json
import re
import zipfile
from xml.etree import ElementTree as ET

import pytest

from minicursos.archivos import RutaFueraDelCurso
from minicursos.exportar import NadaQueExportar, exportar, vista_previa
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


def aprobar_todo(c, carpeta) -> Revision:
    revision = Revision()
    for pieza in piezas_del_curso(c):
        aprobar(revision, pieza, c, carpeta)
    return revision


def test_sin_temario_aprobado_no_se_exporta(curso):
    c, carpeta = curso
    with pytest.raises(NadaQueExportar):
        exportar(c, carpeta, Revision())


def test_exporta_todo_lo_aprobado(curso):
    c, carpeta = curso
    r = exportar(c, carpeta, aprobar_todo(c, carpeta))
    assert r.lecciones == [1, 2, 3]
    assert r.omitidas == []
    assert r.preguntas_moodle == 15
    indice = (r.carpeta / "index.html").read_text(encoding="utf-8")
    assert c.temario.titulo in indice and "recursos/portada.jpg" in indice
    leccion = (r.carpeta / "leccion_2.html").read_text(encoding="utf-8")
    assert 'class="test"' in leccion and "Lección siguiente" in leccion
    # Sin vídeo aprobado (este curso no tiene) se ofrece la narración
    assert "<audio" in leccion and "<video" not in leccion
    soluciones = leccion.split('id="soluciones">')[1].split("</script>")[0]
    assert json.loads(soluciones) == [p.correcta for p in c.tests[1].preguntas]


def test_lo_pendiente_se_queda_fuera(curso):
    c, carpeta = curso
    revision = aprobar_todo(c, carpeta)
    # Edito el texto de la lección 2: su voz queda desactualizada y su test pendiente
    registrar_cambio(revision, "leccion_2.texto", c, "editada")
    aprobar(revision, "leccion_2.texto", c, carpeta)
    r = exportar(c, carpeta, revision)
    assert r.lecciones == [1, 2, 3]
    assert set(r.omitidas) == {
        "leccion_2.voz", "leccion_2.test", "leccion_2.practica", "leccion_2.imagen"
    }
    leccion = (r.carpeta / "leccion_2.html").read_text(encoding="utf-8")
    assert "<audio" not in leccion and 'class="test"' not in leccion and "decidir" not in leccion
    assert r.preguntas_moodle == 10
    assert not (r.carpeta / "recursos" / "leccion_2_voz.mp3").exists()


def test_leccion_sin_texto_aprobado_no_sale(curso):
    c, carpeta = curso
    revision = aprobar_todo(c, carpeta)
    revision.de("leccion_3.texto").estado = "pendiente"
    r = exportar(c, carpeta, revision)
    assert r.lecciones == [1, 2]
    assert not (r.carpeta / "leccion_3.html").exists()
    assert "Lección siguiente" not in (r.carpeta / "leccion_2.html").read_text(encoding="utf-8")


def test_moodle_xml_valido(curso):
    c, carpeta = curso
    r = exportar(c, carpeta, aprobar_todo(c, carpeta))
    raiz = ET.parse(r.moodle).getroot()
    preguntas = raiz.findall("question[@type='multichoice']")
    assert len(preguntas) == 15
    assert len(raiz.findall("question[@type='category']")) == 3
    for q in preguntas:
        fracciones = [a.get("fraction") for a in q.findall("answer")]
        assert sorted(fracciones) == ["0", "0", "0", "100"]


def test_paquete_scorm(curso):
    c, carpeta = curso
    r = exportar(c, carpeta, aprobar_todo(c, carpeta))
    with zipfile.ZipFile(r.scorm) as z:
        nombres = set(z.namelist())
        manifiesto = ET.fromstring(z.read("imsmanifest.xml"))
    assert {"imsmanifest.xml", "index.html", "leccion_1.html", "curso.js"} <= nombres
    ns = {"m": "http://www.imsproject.org/xsd/imscp_rootv1p1p2",
          "adlcp": "http://www.adlnet.org/xsd/adlcp_rootv1p2"}
    assert manifiesto.find("m:metadata/m:schemaversion", ns).text == "1.2"
    items = manifiesto.findall("m:organizations/m:organization/m:item", ns)
    assert len(items) == 4  # tres lecciones y la guía
    scos = [x for x in manifiesto.findall("m:resources/m:resource", ns)
            if x.get("{http://www.adlnet.org/xsd/adlcp_rootv1p2}scormtype") == "sco"]
    assert [x.get("href") for x in scos] == ["leccion_1.html", "leccion_2.html",
                                             "leccion_3.html"]
    # Todo lo que cita el manifiesto está dentro del zip
    for archivo in manifiesto.iter("{http://www.imsproject.org/xsd/imscp_rootv1p1p2}file"):
        assert archivo.get("href") in nombres


def test_nada_del_curso_se_ejecuta_como_html(curso):
    c, carpeta = curso
    malo = '</script><img src=x onerror=alert(1)>"\x0b'
    c.temario.titulo = "Carga/descarga " + malo
    c.lecciones[0].secciones[0].texto += malo
    c.practicas[0].caso.decisiones[0].consecuencia += malo
    c.tests[0].preguntas[0].enunciado += malo
    r = exportar(c, carpeta, aprobar_todo(c, carpeta))
    for pagina in r.carpeta.glob("*.html"):
        assert "<img src=x" not in pagina.read_text(encoding="utf-8"), pagina.name
    raiz = ET.parse(r.moodle).getroot()  # y el carácter de control no rompe el XML
    enunciado = raiz.find("question[@type='multichoice']/questiontext/text").text
    assert "&lt;img" in enunciado and "<img" not in enunciado


def test_un_curso_no_puede_colar_archivos_de_fuera(curso):
    c, carpeta = curso
    (carpeta.parent / "secreto.txt").write_text("no", encoding="utf-8")
    c.imagen("portada").archivo = "../secreto.txt"
    with pytest.raises(RutaFueraDelCurso):
        aprobar_todo(c, carpeta)
    with pytest.raises(RutaFueraDelCurso):
        vista_previa(c, carpeta)


def test_sin_tests_aprobados_no_queda_el_moodle_anterior(curso):
    c, carpeta = curso
    revision = aprobar_todo(c, carpeta)
    assert exportar(c, carpeta, revision).moodle.exists()
    for n in (1, 2, 3):
        revision.de(f"leccion_{n}.test").estado = "pendiente"
    assert exportar(c, carpeta, revision).moodle is None
    assert not (carpeta / "preguntas_moodle.xml").exists()


def test_la_vista_previa_avisa_de_que_es_un_borrador(curso):
    c, carpeta = curso
    indice = vista_previa(c, carpeta)
    for pagina in indice.parent.glob("*.html"):
        texto = pagina.read_text(encoding="utf-8")
        assert "Nadie lo ha revisado" in texto and "revisado por una persona" not in texto
    assert not (carpeta / "curso_scorm12.zip").exists()


def test_los_enlaces_de_la_web_llevan_a_algun_sitio(curso):
    c, carpeta = curso
    r = exportar(c, carpeta, aprobar_todo(c, carpeta))
    for pagina in r.carpeta.glob("*.html"):
        texto = pagina.read_text(encoding="utf-8")
        for destino in re.findall(r'(?:href|src)="([^"]+)"', texto):
            if destino.startswith("#"):
                assert f'id="{destino[1:]}"' in texto, destino
            else:
                assert (r.carpeta / destino.split("#")[0]).exists(), destino
