"""La interacción de las páginas (curso.js), ejecutada con Node y un navegador de mentira."""

import json
import shutil
import subprocess

import pytest

from minicursos.exportar import PLANTILLA

NODE = shutil.which("node")

# Lo justo de navegador para que curso.js arranque en una lección con vídeo y sin test
NAVEGADOR = """
const [ruta, listo] = process.argv.slice(1);
const oyentes = {};
const video = {
  readyState: Number(listo), currentTime: 0.1, duration: 160,
  addEventListener: (tipo, f) => { oyentes[tipo] = f; },
};
const guardado = {
  "cmi.suspend_data": '{"2":{"segundo":65}}', "cmi.core.lesson_status": "incomplete",
};
globalThis.document = {
  documentElement: { classList: { add() {} } },
  body: { dataset: { leccion: "2", lecciones: "1,2,3", curso: "prueba" } },
  getElementById: () => null,
  querySelector: (s) => (s === "video" ? video : null),
  querySelectorAll: () => [],
};
globalThis.window = {
  addEventListener() {},
  API: {
    LMSInitialize: () => "true", LMSCommit: () => "true", LMSFinish: () => "true",
    LMSGetValue: (k) => guardado[k] || "", LMSSetValue: (k, v) => { guardado[k] = v; },
  },
};
require(ruta);
const alArrancar = video.currentTime;
if (oyentes.loadedmetadata) oyentes.loadedmetadata();
console.log(JSON.stringify({ alArrancar, alCargar: video.currentTime }));
"""


def arrancar(ready_state: int) -> dict:
    r = subprocess.run(
        [NODE, "-e", NAVEGADOR, str(PLANTILLA / "curso.js"), str(ready_state)],
        capture_output=True, text=True, encoding="utf-8", check=True, timeout=30,
    )
    return json.loads(r.stdout)


@pytest.mark.skipif(NODE is None, reason="hace falta Node")
def test_el_video_sigue_por_donde_iba():
    # Todavía sin cargar: espera a saber la duración
    assert arrancar(0) == {"alArrancar": 0.1, "alCargar": 65}
    # En un Moodle real el vídeo cargó antes que curso.js y volvía siempre al principio
    assert arrancar(1)["alArrancar"] == 65
