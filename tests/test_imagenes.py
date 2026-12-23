import base64
import io
import json

import pytest
from PIL import Image
from pydantic import ValidationError

from minicursos.esquemas import Leccion
from minicursos.generacion.curso import cargar_curso, generar_texto_curso
from minicursos.generacion.imagenes import ESTILO, generar_imagenes_curso, prompt_imagen
from minicursos.proveedores import curso_falso
from minicursos.proveedores.cloudflare import CloudflareImagen, ErrorCloudflare
from minicursos.proveedores.simulado import ImagenSimulada, TextoSimulado, jpeg_gris


def test_prompt_lleva_el_estilo_comun():
    p = prompt_imagen("A forklift in an aisle.")
    assert p.startswith("A forklift in an aisle. ")
    assert p.endswith(ESTILO)


def test_imagenes_del_curso_simulado(tmp_path, registro):
    carpeta = tmp_path / "curso"
    texto = TextoSimulado(curso_falso.responder)
    curso = generar_texto_curso("Tema de prueba", "operarios", carpeta, registro, texto, texto)

    curso = generar_imagenes_curso(curso, carpeta, registro, ImagenSimulada(
        proveedor="cloudflare", modelo="@cf/black-forest-labs/flux-1-schnell"))

    piezas = [x.pieza for x in curso.imagenes]
    assert piezas[:3] == ["portada", "leccion_1", "leccion_1_seccion_1"]
    assert len(piezas) == len(set(piezas)) == 16  # portada, y 1 + 4 por lección
    for im in curso.imagenes:
        assert (carpeta / im.archivo).exists()
        assert (im.ancho, im.alto) == (1024, 1024)
    assert curso.imagen("leccion_2").prompt.startswith("A warehouse worker")
    assert cargar_curso(carpeta).imagenes == curso.imagenes

    llamadas = [x for x in registro.leer() if x.operacion == "imagen"]
    assert len(llamadas) == 16
    # 4 trozos de 512 x 4,80 + 4 pasos x 9,60 = 57,6 neuronas por imagen
    assert sum(x.neuronas for x in llamadas) == pytest.approx(16 * 57.6)


class ClienteFalso:
    def __init__(self, cuerpo: bytes):
        self.cuerpo = cuerpo
        self.peticiones = []

    def ejecutar(self, modelo, cuerpo):
        self.peticiones.append((modelo, cuerpo))
        return "application/json", self.cuerpo


def test_cloudflare_imagen_mide_lo_que_llega():
    jpeg = jpeg_gris(1024, 768)
    cuerpo = json.dumps({"result": {"image": base64.b64encode(jpeg).decode()}}).encode()
    cliente = ClienteFalso(cuerpo)
    r = CloudflareImagen(cliente).generar_imagen("una carretilla")

    modelo, enviado = cliente.peticiones[0]
    assert modelo == "@cf/black-forest-labs/flux-1-schnell"
    # Solo prompt y pasos: el modelo rechaza tamaño y semilla con un 400
    assert enviado == {"prompt": "una carretilla", "steps": 4}
    assert r.extension == "jpg"
    assert (r.uso.ancho, r.uso.alto, r.uso.pasos) == (1024, 768, 4)
    assert Image.open(io.BytesIO(r.datos)).size == (1024, 768)


def test_cloudflare_imagen_respuesta_rara():
    cliente = ClienteFalso(b'{"result": {}}')
    with pytest.raises(ErrorCloudflare):
        CloudflareImagen(cliente).generar_imagen("x")


def test_cliente_reintenta_429_y_luego_acierta(monkeypatch):
    import urllib.error

    from minicursos.proveedores import cloudflare

    respuestas = []

    class Respuesta:
        headers = {"Content-Type": "application/json"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"{}"

    def urlopen(peticion, timeout):
        respuestas.append(1)
        if len(respuestas) == 1:
            raise urllib.error.HTTPError("u", 429, "demasiadas", {}, io.BytesIO(b"{}"))
        return Respuesta()

    monkeypatch.setattr(cloudflare.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(cloudflare.time, "sleep", lambda s: None)
    tipo, _ = cloudflare.ClienteCloudflare("cuenta", "token").ejecutar("m", {})
    assert tipo == "application/json"
    assert len(respuestas) == 2


def test_cliente_no_reintenta_400(monkeypatch):
    import urllib.error

    from minicursos.proveedores import cloudflare

    llamadas = []

    def urlopen(peticion, timeout):
        llamadas.append(1)
        raise urllib.error.HTTPError("u", 400, "mal", {}, io.BytesIO(b'{"errors": ["seed"]}'))

    monkeypatch.setattr(cloudflare.urllib.request, "urlopen", urlopen)
    with pytest.raises(ErrorCloudflare, match="HTTP 400"):
        cloudflare.ClienteCloudflare("cuenta", "token").ejecutar("m", {})
    assert len(llamadas) == 1


def test_una_leccion_sin_descripcion_de_imagen_no_es_valida():
    datos = curso_falso.leccion_falsa(1).model_dump()
    with pytest.raises(ValidationError):
        Leccion.model_validate({**datos, "descripcion_imagen": ""})
