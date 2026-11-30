/* =========================================================
   Calibración del sensor desde la página
   La página pide medidas al ESP32 (por medio de app.py) y
   al final guarda la calibración; el ESP32 la descarga sola.
   ========================================================= */
(() => {
  "use strict";

  const COLORES = ["ROJO", "AZUL", "VERDE"];
  const NOMBRE = { ROJO: "rojo", AZUL: "azul", VERDE: "verde" };
  const $ = (s) => document.querySelector(s);
  let datos = null;
  let errorServidor = null;
  let ocupado = false;

  // ---------------- Comunicación ----------------
  async function consultar() {
    try {
      const r = await fetch("/api/calibracion", { cache: "no-store" });
      if (!r.ok) throw new Error("El servidor respondió " + r.status);
      datos = await r.json();
      errorServidor = null;
    } catch (e) {
      errorServidor = e.message === "Failed to fetch" ? "No se pudo contactar al servidor" : e.message;
    }
    pintar();
    setTimeout(consultar, 1000);
  }

  async function enviar(ruta, cuerpo) {
    ocupado = true;
    pintar();
    try {
      const r = await fetch(ruta, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cuerpo || {}),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || j.ok === false) throw new Error(j.error || "El servidor respondió " + r.status);
      aviso(null);
      return j;
    } catch (e) {
      aviso(e.message, "error");
      return null;
    } finally {
      ocupado = false;
    }
  }

  // ---------------- Botones ----------------
  $("#btn-iniciar").addEventListener("click", async () => {
    await enviar("/api/calibracion/modo", { activo: true });
  });
  $("#btn-cancelar").addEventListener("click", async () => {
    await enviar("/api/calibracion/modo", { activo: false });
  });
  document.querySelectorAll("[data-medir]").forEach((b) =>
    b.addEventListener("click", async () => {
      await enviar("/api/calibracion/medir", { color: b.dataset.medir });
    }));
  $("#btn-guardar").addEventListener("click", async () => {
    const j = await enviar("/api/calibracion/guardar");
    if (j) aviso("Calibración guardada (versión " + j.guardada.version + "). El ESP32 la aplicará en unos segundos.", "ok");
  });

  // ---------------- Pintado ----------------
  function aviso(texto, tipo) {
    const a = $("#aviso-cal");
    a.hidden = !texto;
    if (texto) {
      a.textContent = texto;
      a.dataset.tipo = tipo === "ok" ? "" : "error";
    }
  }

  function pintar() {
    // Pastilla del ESP32
    const p = $("#pastilla-esp32");
    if (errorServidor || !datos) {
      p.dataset.estado = errorServidor ? "error" : "cargando";
      p.querySelector(".texto").textContent = errorServidor ? "Sin servidor" : "Consultando…";
    } else if (datos.esp32.estado === "en_linea") {
      p.dataset.estado = "ok";
      p.querySelector(".texto").textContent = "ESP32 en línea";
    } else {
      p.dataset.estado = "error";
      p.querySelector(".texto").textContent = "ESP32 sin señal";
    }
    if (!datos) return;

    const modo = datos.modo;
    const espOk = !errorServidor && datos.esp32.estado === "en_linea";
    const cmd = datos.comando;
    const midiendo = cmd && (cmd.estado === "pendiente" || cmd.estado === "midiendo");

    // Calibración actual
    const g = datos.guardada;
    const actual = $("#cal-actual");
    const nota = $("#cal-actual-nota");
    if (!g) {
      actual.textContent = "Sin calibrar";
      actual.dataset.estado = "mal";
      nota.textContent = "La banda no reconocerá colores hasta que guardes una calibración.";
    } else {
      actual.textContent = "Versión " + g.version + " · " + fecha(g.fecha_iso);
      const usada = datos.esp32.calibracion_version;
      if (usada === g.version) {
        actual.dataset.estado = "ok";
        nota.textContent = "El ESP32 está usando esta calibración.";
      } else if (!espOk) {
        actual.dataset.estado = "";
        nota.textContent = "El ESP32 la descargará cuando esté en línea.";
      } else {
        actual.dataset.estado = "";
        nota.textContent = "Enviando al ESP32… (se confirma en unos segundos)";
      }
    }

    // Botones generales
    $("#btn-iniciar").hidden = modo;
    $("#btn-cancelar").hidden = !modo;
    $("#btn-iniciar").disabled = ocupado || !!errorServidor;
    $("#btn-cancelar").disabled = ocupado;
    $("#cal-pasos").classList.toggle("inactivo", !modo);
    $("#cal-modo-nota").textContent = !modo
      ? "Presiona «Iniciar calibración» para empezar."
      : !espOk ? "Esperando al ESP32 (debe estar encendido y conectado al WiFi)…"
      : midiendo ? "Midiendo el cubo " + NOMBRE[cmd.color] + "… no lo muevas"
      : "Banda detenida: coloca un cubo y presiona Medir.";

    // Tarjetas de color
    COLORES.forEach((c) => {
      const art = document.querySelector(`.cal-color[data-color="${c}"]`);
      const v = datos.medidas[c];
      const est = art.querySelector(".cal-estado-color");
      const btn = art.querySelector("[data-medir]");
      let e = "vacio", t = "Sin medir";
      if (cmd && cmd.color === c && midiendo) { e = "midiendo"; t = "Midiendo…"; }
      else if (cmd && cmd.color === c && cmd.estado === "error") { e = "error"; t = cmd.error || "Error"; }
      else if (v) { e = "listo"; t = "Medido ✓"; }
      est.dataset.estado = e;
      est.textContent = t;

      art.querySelector(".cal-valores").textContent = v
        ? `R ${v[0]} · G ${v[1]} · B ${v[2]} · Claro ${v[3]}`
        : "R — · G — · B — · Claro —";
      const tot = v ? v[0] + v[1] + v[2] : 0;
      const [r, gg, b] = v && tot ? [v[0] / tot, v[1] / tot, v[2] / tot] : [0, 0, 0];
      art.querySelector(".cal-barra .r").style.width = (r * 100).toFixed(1) + "%";
      art.querySelector(".cal-barra .g").style.width = (gg * 100).toFixed(1) + "%";
      art.querySelector(".cal-barra .b").style.width = (b * 100).toFixed(1) + "%";

      btn.disabled = !modo || !espOk || midiendo || ocupado;
      btn.textContent = v ? "Medir " + NOMBRE[c] + " otra vez" : "Medir " + NOMBRE[c];
    });

    // ¿Dos colores se parecen demasiado?
    const adv = $("#cal-advertencia");
    const parecidos = [];
    for (let i = 0; i < 3; i++) for (let j = i + 1; j < 3; j++) {
      const a = datos.medidas[COLORES[i]], b = datos.medidas[COLORES[j]];
      if (a && b && distancia(a, b) < 0.06) parecidos.push(NOMBRE[COLORES[i]] + " y " + NOMBRE[COLORES[j]]);
    }
    adv.hidden = !parecidos.length;
    if (parecidos.length) {
      adv.textContent = "Cuidado: " + parecidos.join(", ") +
        " se ven muy parecidos para el sensor. Acerca el sensor a los cubos o tápalo de la luz del cuarto y vuelve a medir.";
    }

    const completas = COLORES.every((c) => datos.medidas[c]);
    $("#btn-guardar").disabled = !modo || !completas || midiendo || ocupado;
  }

  function proporcion(v) {
    const t = v[0] + v[1] + v[2];
    return t ? [v[0] / t, v[1] / t, v[2] / t] : [0, 0, 0];
  }
  function distancia(a, b) {
    const p = proporcion(a), q = proporcion(b);
    return Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
  }
  function fecha(iso) {
    if (!iso) return "—";
    return iso.slice(8, 10) + "/" + iso.slice(5, 7) + "/" + iso.slice(0, 4) + " " + iso.slice(11, 16);
  }

  consultar();
})();
