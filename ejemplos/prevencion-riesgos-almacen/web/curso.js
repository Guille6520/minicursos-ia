// Interacción del curso: avance, subtítulos, casos y test. Funciona abriendo el archivo
// directamente, en una web o dentro de un LMS con SCORM 1.2.
(function () {
  "use strict";
  var raiz = document.documentElement;
  var pagina = document.body.dataset;
  var $ = function (s, en) { return (en || document).querySelector(s); };
  var $$ = function (s, en) { return Array.prototype.slice.call((en || document).querySelectorAll(s)); };
  function datos(id) {
    var nodo = document.getElementById(id);
    return nodo ? JSON.parse(nodo.textContent) : null;
  }

  // --- SCORM ---------------------------------------------------------------------------
  function buscarApi(w) {
    try {
      for (var i = 0; w && i < 10; i++) {
        if (w.API) return w.API;
        if (!w.parent || w.parent === w) return null;
        w = w.parent;
      }
    } catch (e) { /* la ventana de fuera es de otro dominio: no hay LMS */ }
    return null;
  }
  var api = buscarApi(window) || (window.opener ? buscarApi(window.opener) : null);

  // --- Memoria: el LMS si lo hay y, si no, el navegador ----------------------------------
  // Un descanso se acaba a mitad de lección: al volver tiene que estar como se dejó
  var clave = "minicurso:" + pagina.curso;
  function leerNavegador() {
    try { return JSON.parse(localStorage.getItem(clave)) || {}; } catch (e) { return {}; }
  }
  var estado = {};
  if (api) {
    api.LMSInitialize("");
    raiz.classList.add("en-lms");
    try { estado = JSON.parse(api.LMSGetValue("cmi.suspend_data")) || {}; } catch (e) { estado = {}; }
  } else {
    estado = leerNavegador();
  }
  function mio() {
    var n = pagina.leccion || "curso";
    return (estado[n] = estado[n] || {});
  }
  function guardar() {
    if (api) {
      api.LMSSetValue("cmi.suspend_data", JSON.stringify(estado));
      api.LMSCommit("");
      return;
    }
    try { localStorage.setItem(clave, JSON.stringify(estado)); } catch (e) { /* modo privado */ }
  }

  if (api) {
    var inicio = Date.now();
    var situacion = api.LMSGetValue("cmi.core.lesson_status");
    if (!$(".test")) {
      api.LMSSetValue("cmi.core.lesson_status", "completed");
    } else if (situacion === "not attempted" || situacion === "") {
      api.LMSSetValue("cmi.core.lesson_status", "incomplete");
    }
    api.LMSCommit("");
    var cerrado = false;
    window.addEventListener("pagehide", function () {
      if (cerrado) return;
      cerrado = true;
      var s = Math.round((Date.now() - inicio) / 1000);
      var dos = function (x) { return (x < 10 ? "0" : "") + x; };
      api.LMSSetValue("cmi.core.session_time",
        dos(Math.floor(s / 3600)) + ":" + dos(Math.floor(s / 60) % 60) + ":" + dos(s % 60));
      api.LMSFinish("");
    });
  }

  // --- Avance del curso -----------------------------------------------------------------
  function pintarAvance() {
    var lecciones = (pagina.lecciones || "").split(",").filter(Boolean);
    var hechas = lecciones.filter(function (n) { return estado[n] && estado[n].hecha; });
    var barra = $(".avance i");
    if (barra) barra.style.width = (100 * hechas.length / (lecciones.length || 1)) + "%";
    var texto = $("#avance-texto");
    if (texto) texto.textContent = hechas.length + " de " + lecciones.length + " hechas";
    $$("[data-estado-leccion]").forEach(function (x) {
      var e = estado[x.dataset.estadoLeccion] || {};
      x.hidden = !e.hecha;
      if (e.nota !== undefined) x.textContent = "Hecha, " + e.nota + " % en el test";
    });
    var seguir = $("#seguir");
    if (seguir && hechas.length) {
      var falta = lecciones.filter(function (n) { return hechas.indexOf(n) < 0; })[0];
      seguir.textContent = falta ? "Seguir por la lección " + falta : "Repasar el curso";
      if (falta) seguir.href = "leccion_" + falta + ".html";
    }
  }

  // --- Vídeo: subtítulos, capítulos y por dónde iba ---------------------------------------
  var video = $("video");
  if (video) {
    var frases = datos("subtitulos") || [];
    if (frases.length && window.VTTCue) {
      // Por código y no con <track>: abriendo el archivo sin servidor, Chrome no deja
      // cargar un .vtt aparte
      var pista = video.addTextTrack("captions", "Español", "es");
      frases.forEach(function (f) { pista.addCue(new VTTCue(f[0], f[1], f[2])); });
      pista.mode = "showing";
    }
    var capitulos = $$(".capitulos button");
    capitulos.forEach(function (b) {
      b.addEventListener("click", function () {
        video.currentTime = Number(b.dataset.segundo) + 0.05;
        video.play();
      });
    });
    var ultimo = 0;
    video.addEventListener("timeupdate", function () {
      var actual = null;
      capitulos.forEach(function (b) {
        if (Number(b.dataset.segundo) <= video.currentTime) actual = b;
        b.removeAttribute("aria-current");
      });
      if (actual) actual.setAttribute("aria-current", "true");
      if (Math.abs(video.currentTime - ultimo) > 5) {
        ultimo = video.currentTime;
        mio().segundo = Math.floor(ultimo);
        guardar();
      }
    });
    video.addEventListener("ended", function () { mio().segundo = 0; guardar(); });
    if (mio().segundo > 5) {
      var retomar = function () { video.currentTime = mio().segundo; };
      // Con el vídeo en caché, sus datos llegan antes que este archivo y el evento ya ha pasado
      if (video.readyState >= 1) retomar();
      else video.addEventListener("loadedmetadata", retomar);
    }
  }

  // --- Caso práctico ----------------------------------------------------------------------
  $$(".caso").forEach(function (caso) {
    var salida = $(".consecuencia", caso);
    $$(".decisiones button", caso).forEach(function (b) {
      b.addEventListener("click", function () {
        $$(".decisiones button", caso).forEach(function (o) {
          o.setAttribute("aria-pressed", String(o === b));
        });
        salida.textContent = "";
        var titulo = document.createElement("strong");
        titulo.textContent = b.dataset.adecuada === "1" ? "Buena decisión." : "Mira lo que pasa.";
        salida.appendChild(titulo);
        salida.appendChild(document.createTextNode(b.dataset.consecuencia));
      });
    });
  });

  // --- Lista para el puesto ---------------------------------------------------------------
  $$(".lista input").forEach(function (casilla, i) {
    var marcadas = mio().lista || [];
    casilla.checked = marcadas.indexOf(i) >= 0;
    casilla.addEventListener("change", function () {
      mio().lista = $$(".lista input").reduce(function (r, c, j) {
        return c.checked ? r.concat(j) : r;
      }, []);
      guardar();
    });
  });

  // --- Test: una pregunta cada vez --------------------------------------------------------
  var test = $(".test");
  if (test) {
    var soluciones = datos("soluciones");
    var preguntas = $$(".pregunta", test);
    var comprobar = $("#comprobar"), siguiente = $("#siguiente"), repetir = $("#repetir");
    var final = $(".final", test), aviso = $(".aviso-test", test), contador = $("#contador");
    var i = 0, aciertos = 0;

    function mostrar() {
      preguntas.forEach(function (p, j) { p.hidden = j !== i; });
      contador.textContent = "Pregunta " + (i + 1) + " de " + preguntas.length;
      comprobar.hidden = false; siguiente.hidden = true; repetir.hidden = true;
      final.hidden = true; aviso.textContent = "";
    }
    function empezar() {
      i = 0; aciertos = 0;
      preguntas.forEach(function (p) {
        p.disabled = false;
        $$("input", p).forEach(function (x) { x.checked = false; });
        $$(".opcion", p).forEach(function (o) { o.classList.remove("buena", "mala"); });
        $$(".opcion b", p).forEach(function (b) { b.remove(); });
        $(".explicacion", p).hidden = true;
      });
      mostrar();
    }
    function marcar(opcion, clase, texto) {
      var b = document.createElement("b");
      b.textContent = texto;
      opcion.classList.add(clase);
      opcion.appendChild(b);
    }
    comprobar.addEventListener("click", function () {
      var p = preguntas[i];
      var elegida = $("input:checked", p);
      if (!elegida) { aviso.textContent = "Elige una opción antes de comprobar."; return; }
      var opciones = $$(".opcion", p);
      var bien = Number(elegida.value) === soluciones[i];
      if (bien) aciertos++;
      else marcar(opciones[Number(elegida.value)], "mala", "✕ No es esta");
      marcar(opciones[soluciones[i]], "buena", "✓ Correcta");
      p.disabled = true;
      $(".explicacion", p).hidden = false;
      $(".repasa", p) && ($(".repasa", p).hidden = bien);
      aviso.textContent = bien ? "Correcta." : "No es esa. La correcta está marcada.";
      comprobar.hidden = true; siguiente.hidden = false;
      siguiente.textContent = i + 1 < preguntas.length ? "Siguiente pregunta" : "Ver el resultado";
      siguiente.focus();
    });
    siguiente.addEventListener("click", function () {
      if (++i < preguntas.length) {
        mostrar();
        $("input", preguntas[i]).focus();
        return;
      }
      var nota = Math.round(100 * aciertos / preguntas.length);
      var aprobado = nota >= Number(test.dataset.notaMinima);
      preguntas.forEach(function (p) { p.hidden = true; });
      siguiente.hidden = true; repetir.hidden = false; final.hidden = false;
      contador.textContent = "Resultado";
      aviso.textContent = "";
      $(".nota", final).textContent = aciertos + " de " + preguntas.length;
      $(".veredicto", final).textContent = aprobado
        ? "Test superado."
        : "Todavía no llegas al aprobado. Repasa la lección y vuelve a intentarlo.";
      final.focus();
      registrar(nota, aprobado);
    });
    repetir.addEventListener("click", function () { empezar(); $("input", preguntas[0]).focus(); });
    empezar();
  }

  function registrar(nota, aprobado) {
    var e = mio();
    // Vale la mejor nota: repetir el test para practicar no puede quitar un aprobado
    e.nota = Math.max(nota, e.nota || 0);
    if (aprobado) e.hecha = true;
    if (api) {
      api.LMSSetValue("cmi.core.score.min", "0");
      api.LMSSetValue("cmi.core.score.max", "100");
      api.LMSSetValue("cmi.core.score.raw", String(e.nota));
      api.LMSSetValue("cmi.core.lesson_status", e.hecha ? "passed" : "failed");
    }
    guardar();
    pintarAvance();
  }

  // Una lección sin test se da por hecha al llegar al final
  if (!test && pagina.leccion && window.IntersectionObserver) {
    new IntersectionObserver(function (vistos) {
      if (vistos[0].isIntersecting) { mio().hecha = true; guardar(); pintarAvance(); }
    }).observe($("footer"));
  }
  $$("[data-imprimir]").forEach(function (b) {
    b.addEventListener("click", function () { window.print(); });
  });
  pintarAvance();
})();
