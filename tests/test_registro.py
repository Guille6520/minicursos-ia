import json

import pytest
from pydantic import ValidationError

from minicursos.precios import PrecioDesconocido
from minicursos.proveedores.base import llamar_registrando
from minicursos.proveedores.simulado import (
    ErrorSimulado,
    ImagenSimulada,
    TextoSimulado,
    VozSimulada,
)
from minicursos.registro import (
    PresupuestoAgotado,
    Registro,
    construir_informe,
    guardar_informe,
    tachar_secretos,
)


def test_llamada_correcta_queda_registrada(registro):
    texto = TextoSimulado(["uno dos tres"], proveedor="anthropic", modelo="claude-haiku-5-5")
    r = llamar_registrando(
        registro, "temario", "texto", texto, lambda: texto.generar_texto("sis", "hola mundo")
    )
    assert r.texto == "uno dos tres"

    [llamada] = registro.leer()
    assert llamada.pieza == "temario"
    assert llamada.proveedor == "anthropic"
    assert llamada.tokens_entrada == 3
    assert llamada.tokens_salida == 3
    assert llamada.coste_usd > 0
    assert llamada.latencia_s >= 0
    assert llamada.error is None


def test_error_se_registra_y_se_propaga(registro):
    texto = TextoSimulado(fallos_iniciales=1)
    with pytest.raises(ErrorSimulado):
        llamar_registrando(
            registro, "leccion_1.texto", "texto", texto, lambda: texto.generar_texto("s", "m")
        )
    [llamada] = registro.leer()
    assert "ErrorSimulado" in llamada.error
    assert llamada.coste_usd == 0


def test_las_claves_no_llegan_al_registro(registro):
    clave = "sk-ant-clave-secreta-123"

    def falla_con_clave():
        raise RuntimeError(f"401 con cabecera x-api-key: {clave}")

    texto = TextoSimulado()
    with pytest.raises(RuntimeError):
        llamar_registrando(registro, "temario", "texto", texto, falla_con_clave)

    contenido = registro.ruta.read_text(encoding="utf-8")
    assert clave not in contenido
    assert "***" in contenido


def test_tachar_secretos_ignora_cadenas_vacias_o_cortas():
    assert tachar_secretos("hola", ["", "ho"]) == "hola"


def test_modelo_sin_precio_falla_antes_de_llamar(registro):
    llamado = []
    texto = TextoSimulado(proveedor="anthropic", modelo="modelo-inventado")

    def llamada():
        llamado.append(1)
        return texto.generar_texto("s", "m")

    with pytest.raises(PrecioDesconocido):
        llamar_registrando(registro, "temario", "texto", texto, llamada)
    assert llamado == []
    assert registro.leer() == []


def test_informe_agrupa_por_pieza_y_operacion(registro, datos_precios):
    texto = TextoSimulado(["a b c d"], proveedor="anthropic", modelo="claude-haiku-5-5")
    imagen = ImagenSimulada(proveedor="cloudflare", modelo="@cf/black-forest-labs/flux-1-schnell")
    voz = VozSimulada(proveedor="edge", modelo="es-ES-ElviraNeural")

    llamar_registrando(registro, "leccion_1.texto", "texto", texto,
                       lambda: texto.generar_texto("s", "m"))
    llamar_registrando(registro, "leccion_1.imagen", "imagen", imagen,
                       lambda: imagen.generar_imagen("p"))
    llamar_registrando(registro, "leccion_1.voz", "voz", voz,
                       lambda: voz.generar_voz("hola"))

    informe = construir_informe(registro, datos_precios)
    assert informe["total"]["llamadas"] == 3
    assert set(informe["por_operacion"]) == {"texto", "imagen", "voz"}
    assert informe["por_pieza"]["leccion_1.imagen"]["neuronas"] == pytest.approx(57.6)
    assert informe["por_pieza"]["leccion_1.voz"]["caracteres"] == 4
    total = sum(p["coste_usd"] for p in informe["por_pieza"].values())
    assert informe["total"]["coste_usd"] == pytest.approx(total, abs=1e-6)

    ruta = guardar_informe(registro, datos_precios)
    assert json.loads(ruta.read_text(encoding="utf-8"))["total"]["llamadas"] == 3


def test_el_tiempo_de_reloj_queda_en_la_foto_de_la_generacion(registro, datos_precios):
    guardar_informe(registro, datos_precios, tiempo_reloj_s=80.04)
    guardar_informe(registro, datos_precios)  # una regeneración posterior
    foto = json.loads((registro.carpeta / "informe_generacion.json").read_text(encoding="utf-8"))
    assert foto["tiempo_reloj_s"] == 80.0


def test_una_linea_a_medias_al_final_no_impide_leer(registro):
    texto = TextoSimulado()
    llamar_registrando(registro, "temario", "texto", texto, lambda: texto.generar_texto("s", "m"))
    with registro.ruta.open("a", encoding="utf-8") as f:
        f.write('{"momento": "2026-12-2')
    assert len(registro.leer()) == 1


@pytest.mark.parametrize("cortada", [
    b'{"momento": "2026-12-2',
    # Cortada en medio de una o con tilde: ni siquiera es texto válido
    '{"momento": "2026-12-23", "error": "sin conexi\u00f3'.encode()[:-1],
])
def test_despues_de_una_linea_a_medias_se_puede_seguir_escribiendo(registro, tabla, cortada):
    texto = TextoSimulado()
    pedir = lambda: texto.generar_texto("s", "m")  # noqa: E731
    llamar_registrando(registro, "temario", "texto", texto, pedir)
    with registro.ruta.open("ab") as f:
        f.write(cortada)

    otro = Registro(registro.carpeta, tabla)
    assert [x.pieza for x in otro.leer()] == ["temario"]
    llamar_registrando(otro, "leccion_1.texto", "texto", texto, pedir)
    llamar_registrando(otro, "leccion_2.texto", "texto", texto, pedir)
    assert [x.pieza for x in otro.leer()] == ["temario", "leccion_1.texto", "leccion_2.texto"]


def test_una_llamada_entera_sin_salto_de_linea_no_se_pierde(registro, tabla):
    texto = TextoSimulado()
    pedir = lambda: texto.generar_texto("s", "m")  # noqa: E731
    llamar_registrando(registro, "temario", "texto", texto, pedir)
    registro.ruta.write_bytes(registro.ruta.read_bytes().rstrip())
    llamar_registrando(Registro(registro.carpeta, tabla), "portada", "texto", texto, pedir)
    assert [x.pieza for x in registro.leer()] == ["temario", "portada"]


def test_una_linea_rota_en_medio_se_ve(registro):
    texto = TextoSimulado()
    pedir = lambda: texto.generar_texto("s", "m")  # noqa: E731
    llamar_registrando(registro, "temario", "texto", texto, pedir)
    buena = registro.ruta.read_bytes()
    registro.ruta.write_bytes(b"rota\n" + buena)
    with pytest.raises(ValidationError):
        registro.leer()


def test_el_tope_de_gasto_para_antes_de_llamar(tmp_path, tabla):
    registro = Registro(tmp_path / "c", tabla, tope_eur=0.000001)
    texto = TextoSimulado(["a " * 100], proveedor="anthropic", modelo="claude-haiku-5-5")
    pedir = lambda: texto.generar_texto("s", "m")  # noqa: E731
    llamar_registrando(registro, "temario", "texto", texto, pedir)
    with pytest.raises(PresupuestoAgotado):
        llamar_registrando(registro, "leccion_1.texto", "texto", texto, pedir)
    assert len(texto.llamadas) == 1


def test_el_tope_cuenta_lo_gastado_en_ejecuciones_anteriores(tmp_path, tabla):
    texto = TextoSimulado(["a " * 100], proveedor="anthropic", modelo="claude-haiku-5-5")
    pedir = lambda: texto.generar_texto("s", "m")  # noqa: E731
    primera = Registro(tmp_path / "c", tabla)
    llamar_registrando(primera, "temario", "texto", texto, pedir)

    # Cada ejecución cabe por separado, pero las dos juntas no
    tope = primera.gastado_eur * 1.5
    segunda = Registro(tmp_path / "c", tabla, tope_eur=tope)
    assert segunda.gastado_eur == primera.gastado_eur
    llamar_registrando(segunda, "leccion_1.texto", "texto", texto, pedir)
    with pytest.raises(PresupuestoAgotado, match=r"sube TOPE_GASTO_EUR en el \.env"):
        llamar_registrando(
            Registro(tmp_path / "c", tabla, tope_eur=tope), "leccion_2.texto", "texto", texto, pedir
        )
    assert len(texto.llamadas) == 2
    # Otro curso empieza de cero
    assert Registro(tmp_path / "otro", tabla, tope_eur=tope).gastado_eur == 0
