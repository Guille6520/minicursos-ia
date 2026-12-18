import pytest

from minicursos.config import cargar_precios
from minicursos.precios import TablaPrecios
from minicursos.registro import Registro


@pytest.fixture
def datos_precios() -> dict:
    return cargar_precios()


@pytest.fixture
def tabla(datos_precios) -> TablaPrecios:
    return TablaPrecios(datos_precios)


@pytest.fixture
def registro(tmp_path, tabla) -> Registro:
    return Registro(tmp_path / "curso", tabla, secretos=["sk-ant-clave-secreta-123"])
