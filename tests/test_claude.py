"""El proveedor de Claude con un cliente falso: comprueba qué se envía y cómo se lee la
respuesta, sin tocar la red."""

from types import SimpleNamespace

from minicursos.esquemas import Temario
from minicursos.proveedores.claude import ClaudeTexto


class ClienteFalso:
    def __init__(self, texto="{}", stop_reason="end_turn"):
        self.peticiones = []
        self._texto = texto
        self._stop = stop_reason
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.peticiones.append(kwargs)
        return SimpleNamespace(
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text=self._texto),
            ],
            usage=SimpleNamespace(
                input_tokens=100, output_tokens=50,
                cache_creation_input_tokens=None, cache_read_input_tokens=5,
            ),
            stop_reason=self._stop,
        )


def test_peticion_con_esquema():
    cliente = ClienteFalso('{"a": 1}')
    claude = ClaudeTexto("claude-haiku-5-5", esfuerzo="low", cliente=cliente)
    r = claude.generar_texto("sistema", "mensaje", esquema=Temario.model_json_schema())

    [p] = cliente.peticiones
    assert p["model"] == "claude-haiku-5-5"
    assert p["system"] == "sistema"
    assert p["messages"] == [{"role": "user", "content": "mensaje"}]
    assert p["output_config"]["effort"] == "low"
    formato = p["output_config"]["format"]
    assert formato["type"] == "json_schema"
    # El SDK pasa los mínimos y máximos a la descripción; no deben quedar como claves
    assert "minItems" not in str(formato["schema"]["properties"]["lecciones"].keys())

    assert r.texto == '{"a": 1}'
    assert r.uso.tokens_entrada == 105
    assert r.uso.tokens_salida == 50
    assert r.motivo_fin == "end_turn"


def test_peticion_sin_esquema_no_lleva_formato():
    cliente = ClienteFalso("hola")
    ClaudeTexto("claude-haiku-5-5", cliente=cliente).generar_texto("s", "m")
    assert "format" not in cliente.peticiones[0]["output_config"]


def test_motivo_de_parada_se_conserva():
    cliente = ClienteFalso("{", stop_reason="max_tokens")
    r = ClaudeTexto("claude-haiku-5-5", cliente=cliente).generar_texto("s", "m")
    assert r.motivo_fin == "max_tokens"
