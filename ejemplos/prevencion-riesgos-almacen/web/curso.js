(function () {
  function buscarApi(w) {
    var saltos = 0;
    while (w && !w.API && w.parent && w.parent !== w && saltos < 10) {
      w = w.parent;
      saltos++;
    }
    return w && w.API ? w.API : null;
  }
  var api = buscarApi(window) || (window.opener ? buscarApi(window.opener) : null);
  var test = document.querySelector(".test");

  if (api) {
    api.LMSInitialize("");
    document.documentElement.classList.add("en-lms");
    if (!test) {
      api.LMSSetValue("cmi.core.lesson_status", "completed");
    } else if (api.LMSGetValue("cmi.core.lesson_status") === "not attempted") {
      api.LMSSetValue("cmi.core.lesson_status", "incomplete");
    }
    api.LMSCommit("");
    var cerrado = false;
    window.addEventListener("pagehide", function () {
      if (!cerrado) { cerrado = true; api.LMSFinish(""); }
    });
  }

  if (!test) return;
  var soluciones = JSON.parse(document.getElementById("soluciones").textContent);
  test.querySelector("button").addEventListener("click", function () {
    var aciertos = 0;
    test.querySelectorAll(".pregunta").forEach(function (p, i) {
      var marcada = p.querySelector("input:checked");
      var bien = marcada && Number(marcada.value) === soluciones[i];
      if (bien) aciertos++;
      p.classList.add("corregida");
      p.classList.toggle("acierto", !!bien);
      p.classList.toggle("fallo", !bien);
    });
    var nota = Math.round(100 * aciertos / soluciones.length);
    var minima = Number(test.dataset.notaMinima);
    test.querySelector(".resultado").textContent =
      aciertos + " de " + soluciones.length + " correctas" +
      (nota >= minima ? ". Test superado." : ". Repasa la lección y vuelve a intentarlo.");
    if (api) {
      api.LMSSetValue("cmi.core.score.min", "0");
      api.LMSSetValue("cmi.core.score.max", "100");
      api.LMSSetValue("cmi.core.score.raw", String(nota));
      api.LMSSetValue("cmi.core.lesson_status", nota >= minima ? "passed" : "failed");
      api.LMSCommit("");
    }
  });
})();
