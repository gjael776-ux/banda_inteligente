/* =========================================================
   Banda Inteligente — lógica de la página de monitoreo
   Consulta /api/datos cada 5 s y actualiza la vista.
   El único control es el botón de encendido/apagado de la banda (/api/control).
   Con ?demo=1 en la URL usa datos ficticios (claramente marcados).
   ========================================================= */
(() => {
  "use strict";

  const INTERVALO_MS = 5000;
  const TIEMPO_ESPERA_MS = 4500;
  const COLORES = ["ROJO", "AZUL", "VERDE"];
  const NOMBRE = { ROJO: "Rojo", AZUL: "Azul", VERDE: "Verde" };
  const DESTINO = { AZUL: "Servo 1", ROJO: "Servo 2", VERDE: "final de la banda" };
  const CIRC = 2 * Math.PI * 46; // perímetro del anillo
  const MODO_DEMO = new URLSearchParams(location.search).get("demo") === "1";

  const $ = (sel) => document.querySelector(sel);

  // Estado de la página
  const st = {
    datos: null,            // última respuesta correcta
    ultimaOk: null,         // Date de la última respuesta correcta
    errorServidor: null,    // texto del último error de red / servidor
    desfase: 0,             // diferencia reloj servidor - navegador (ms)
    filtro: "TODOS",
    firmaTabla: "",
    maxIdVisto: null,
    temporizador: null,
    numeros: {},
  };

  document.getElementById("intervalo-s").textContent = INTERVALO_MS / 1000;

  // ---------------------------------------------------------
  // Consulta periódica
  // ---------------------------------------------------------
  async function consultar() {
    clearTimeout(st.temporizador);
    try {
      const datos = MODO_DEMO ? demo.siguiente() : await pedirDatos();
      st.datos = datos;
      st.ultimaOk = new Date();
      st.errorServidor = null;
      if (datos.servidor && datos.servidor.hora) {
        st.desfase = Date.parse(datos.servidor.hora) - Date.now();
      }
    } catch (err) {
      st.errorServidor = err.message || "Sin respuesta";
    }
    pintar();
    if (!document.hidden) st.temporizador = setTimeout(consultar, INTERVALO_MS);
  }

  async function pedirDatos() {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), TIEMPO_ESPERA_MS);
    try {
      const r = await fetch("/api/datos", { cache: "no-store", signal: ctrl.signal });
      if (!r.ok) throw new Error(`El servidor respondió ${r.status}`);
      return await r.json();
    } catch (e) {
      if (e.name === "AbortError") throw new Error("El servidor no respondió a tiempo");
      if (e instanceof TypeError) throw new Error("No se pudo contactar al servidor");
      throw e;
    } finally {
      clearTimeout(t);
    }
  }

  // Pausa cuando la pestaña no está visible (ahorra peticiones)
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(st.temporizador);
    else consultar();
  });

  // Filtro del historial (solo cambia la vista, no el prototipo)
  document.querySelectorAll(".segmentos button").forEach((b) => {
    b.addEventListener("click", () => {
      st.filtro = b.dataset.filtro;
      document.querySelectorAll(".segmentos button").forEach((x) =>
        x.setAttribute("aria-checked", String(x === b)));
      st.firmaTabla = "";
      pintarTabla();
    });
  });

  // ---------------------------------------------------------
  // Pintado general
  // ---------------------------------------------------------
  function pintar() {
    pintarEncabezado();
    pintarAviso();
    pintarResumen();
    pintarProceso();
    pintarTabla();
    pintarEstado();
    pintarControl();
    pintarVelocidad();
  }

  function estadoGlobal() {
    if (MODO_DEMO) return "demo";
    if (st.errorServidor) return "error";
    if (!st.datos) return "cargando";
    return st.datos.sheets.estado === "ok" ? "ok" : "parcial";
  }

  function pintarEncabezado() {
    const p = $("#pastilla-conexion");
    const g = estadoGlobal();
    const textos = {
      demo: "Datos de demostración",
      error: "Sin conexión con el servidor",
      cargando: "Conectando…",
      ok: "Conectado",
      parcial: "Servidor en línea · Sheets sin acceso",
    };
    p.dataset.estado = g;
    p.querySelector(".texto").textContent = textos[g];

    const h = $("#hora-actualizacion");
    h.textContent = st.ultimaOk ? horaCorta(st.ultimaOk) + (st.errorServidor ? " (datos sin actualizar)" : "") : "—";
  }

  function pintarAviso() {
    const a = $("#aviso");
    let tipo = null, html = "";
    const sh = st.datos && st.datos.sheets;

    if (MODO_DEMO) {
      tipo = "demo";
      html = "<b>Modo demostración.</b> Los datos de esta página son ficticios y se generan en el navegador. No provienen de la banda ni de Google Sheets. Quita <code>?demo=1</code> de la dirección para ver los datos reales.";
    } else if (st.errorServidor) {
      tipo = "error";
      html = `<b>Sin comunicación con el servidor.</b> ${esc(st.errorServidor)}. ` +
        (st.ultimaOk ? `Se muestran los últimos datos recibidos a las ${horaCorta(st.ultimaOk)}.` : "Todavía no se ha recibido ningún dato.") +
        " Se reintentará automáticamente.";
    } else if (sh && sh.estado === "sin_configurar") {
      tipo = "config";
      html = `<b>Google Sheets no está configurado.</b> ${esc(sh.mensaje)} Revisa el archivo LEEME.md.`;
    } else if (sh && sh.estado === "error") {
      tipo = "error";
      html = `<b>No se pudo acceder a Google Sheets.</b> ${esc(sh.mensaje)}`;
    }

    a.hidden = !tipo;
    if (tipo) { a.dataset.tipo = tipo; a.innerHTML = html; }
  }

  // ---------------------------------------------------------
  // B. Resumen y anillo
  // ---------------------------------------------------------
  function pintarResumen() {
    const tot = st.datos && st.datos.totales;
    const total = tot ? tot.TOTAL : null;

    ponerNumero("TOTAL", total);
    $("#pie-TOTAL").textContent = tot
      ? `Calculado de ${st.datos.total_registros} registro${st.datos.total_registros === 1 ? "" : "s"} en Google Sheets`
      : (st.datos || st.errorServidor ? "Sin acceso a los registros" : "Esperando datos…");

    let acumulado = 0;
    COLORES.forEach((c) => {
      const n = tot ? tot[c] : null;
      const pct = tot && total > 0 ? (n / total) * 100 : 0;
      ponerNumero(c, n);
      $(`#b-${c}`).style.width = pct.toFixed(1) + "%";
      $(`#pie-${c}`).textContent = tot ? (total > 0 ? `${pct.toFixed(0)} % del total` : "Sin objetos aún") : "—";

      // Anillo
      const largo = (pct / 100) * CIRC;
      const arco = $(`#anillo-${c}`);
      arco.style.strokeDasharray = `${largo} ${CIRC - largo}`;
      arco.style.strokeDashoffset = String(-acumulado);
      acumulado += largo;

      const li = document.querySelector(`#leyenda li[data-color="${c}"] b`);
      li.innerHTML = tot ? `${n}<small>${total > 0 ? pct.toFixed(0) + " %" : ""}</small>` : "—";
    });
    $("#anillo-total").textContent = total === null ? "—" : total;
  }

  function ponerNumero(clave, valor) {
    const el = $(`#n-${clave}`);
    const texto = valor === null || valor === undefined ? "—" : String(valor);
    if (el.textContent !== texto) {
      const antes = st.numeros[clave];
      el.textContent = texto;
      if (antes !== undefined && antes !== null && valor !== null) {
        el.classList.remove("cambio"); void el.offsetWidth; el.classList.add("cambio");
      }
    }
    st.numeros[clave] = valor;
  }

  // ---------------------------------------------------------
  // C. Proceso
  // ---------------------------------------------------------
  function pintarProceso() {
    const d = st.datos;
    const esp = d && d.esp32;
    const enLinea = !st.errorServidor && esp && esp.estado === "en_linea";
    const ult = d && d.ultimo_registro;
    const sh = d && d.sheets;

    // 1. Transporte
    if (enLinea && esp.estado_banda) etapa(1, "activo", `Reportado por el ESP32: ${capital(esp.estado_banda)}`);
    else etapa(1, "sin-datos", "Sin datos en vivo del motor");

    // 2. Detección
    if (enLinea && esp.ultimo_color && esp.ultima_deteccion_iso)
      etapa(2, "activo", `Último color leído: ${NOMBRE[esp.ultimo_color]} · ${hace(esp.ultima_deteccion_iso)}`);
    else if (enLinea) etapa(2, "activo", "Sensor en espera, sin lecturas recientes");
    else etapa(2, "sin-datos", "Sin datos en vivo del sensor");

    // 3. Procesamiento
    if (!esp || st.errorServidor) etapa(3, "sin-datos", "Desconocido (sin servidor)");
    else if (esp.estado === "en_linea") etapa(3, "activo", `ESP32 en línea · último contacto ${hace(esp.ultimo_latido_iso)}`);
    else if (esp.estado === "sin_senal") etapa(3, "error", `Sin señal desde ${horaDeIso(esp.ultimo_latido_iso)}`);
    else etapa(3, "sin-datos", "El ESP32 aún no se ha comunicado con el servidor");

    // 4. Clasificación (último registro guardado)
    if (ult && COLORES.includes(ult.color))
      etapa(4, "activo", `Último: ${NOMBRE[ult.color]} → ${DESTINO[ult.color]} · ${ult.hora}`);
    else if (d && d.registros && d.registros.length === 0) etapa(4, "sin-datos", "Aún no hay objetos clasificados");
    else etapa(4, "sin-datos", "Sin datos");

    // 5. Registro
    if (sh && sh.estado === "ok" && !st.errorServidor)
      etapa(5, "activo", ult ? `Hoja accesible · último ID ${ult.id} (${ult.fecha})` : "Hoja accesible · sin registros");
    else if (sh && sh.estado === "sin_configurar") etapa(5, "error", "Google Sheets sin configurar");
    else if (sh && sh.estado === "error") etapa(5, "error", "Error al acceder a la hoja");
    else etapa(5, "sin-datos", "Sin datos");

    // Esquema: resalta el contenedor del último objeto registrado
    document.querySelectorAll(".estacion").forEach((g) =>
      g.classList.toggle("ultimo", !!ult && g.dataset.color === ult.color));
    const colorLcd = enLinea && esp.ultimo_color ? esp.ultimo_color : (ult && ult.color);
    const lcdValido = colorLcd && NOMBRE[colorLcd];
    $("#svg-lcd").textContent = lcdValido ? colorLcd : "SIN DATOS";
    $("#svg-lcd-grupo").dataset.color = lcdValido ? colorLcd : "";   // la LCD toma el color del cubo
    $("#svg-esp").dataset.estado = enLinea ? "en_linea" : "otro";
  }

  function etapa(n, estado, texto) {
    const li = $(`#etapa-${n}`);
    li.dataset.estado = estado;
    li.querySelector(".valor").textContent = texto;
  }

  // ---------------------------------------------------------
  // D. Historial
  // ---------------------------------------------------------
  function pintarTabla() {
    const d = st.datos;
    const cuerpo = $("#cuerpo-tabla");
    const vacia = $("#tabla-vacia");
    const pie = $("#pie-tabla");
    const regs = d && d.registros;

    // Sin datos utilizables
    if (!regs) {
      cuerpo.replaceChildren();
      st.firmaTabla = "";
      if (st.errorServidor && !d) mostrarVacio("error", "⚠️", "Sin comunicación con el servidor", "No fue posible obtener los registros. Verifica que app.py esté en ejecución.");
      else if (d && d.sheets.estado === "sin_configurar") mostrarVacio("error", "⚙️", "Google Sheets no está configurado", d.sheets.mensaje);
      else if (d) mostrarVacio("error", "⚠️", "No se pudieron consultar los registros", d.sheets.mensaje);
      else mostrarVacio("", "⏳", "Cargando registros…", "");
      pie.textContent = "";
      return;
    }

    if (regs.length === 0) {
      cuerpo.replaceChildren();
      st.firmaTabla = "";
      mostrarVacio("", "📭", "Aún no hay clasificaciones registradas", "Cuando el ESP32 envíe el primer objeto clasificado aparecerá aquí.");
      pie.textContent = "";
      return;
    }

    const filtrados = st.filtro === "TODOS" ? regs : regs.filter((r) => r.color === st.filtro);
    const firma = `${st.filtro}|${d.total_registros}|${regs[0].id}|${filtrados.length}`;
    if (firma !== st.firmaTabla) {
      const maxPrevio = st.maxIdVisto;
      const frag = document.createDocumentFragment();
      filtrados.forEach((r) => {
        const tr = document.createElement("tr");
        if (maxPrevio !== null && r.id !== null && r.id > maxPrevio) tr.className = "nuevo";
        tr.append(
          celda(r.id ?? "—", "id"),
          celdaColor(r.color),
          celda(r.cantidad ?? "—", "der"),
          celda(r.fecha || "—"),
          celda(r.hora || "—"),
        );
        frag.append(tr);
      });
      cuerpo.replaceChildren(frag);
      st.firmaTabla = firma;
      const ids = regs.map((r) => r.id).filter((x) => x !== null);
      if (ids.length) st.maxIdVisto = Math.max(...ids);
    }

    if (filtrados.length === 0) mostrarVacio("", "🔍", `No hay registros de color ${NOMBRE[st.filtro].toLowerCase()}`, "");
    else vacia.hidden = true;

    const mostrados = regs.length;
    pie.textContent = mostrados < d.total_registros
      ? `Se muestran los ${mostrados} registros más recientes de ${d.total_registros} en la hoja.`
      : `${d.total_registros} registro${d.total_registros === 1 ? "" : "s"} en la hoja · más recientes primero.`;
  }

  function mostrarVacio(tipo, icono, titulo, texto) {
    const v = $("#tabla-vacia");
    v.hidden = false;
    v.dataset.tipo = tipo;
    v.querySelector(".vacio-icono").textContent = icono;
    v.querySelector(".vacio-titulo").textContent = titulo;
    v.querySelector(".vacio-texto").textContent = texto || "";
  }

  function celda(valor, clase) {
    const td = document.createElement("td");
    if (clase) td.className = clase;
    td.textContent = valor;
    return td;
  }

  function celdaColor(color) {
    const td = document.createElement("td");
    const s = document.createElement("span");
    const valido = COLORES.includes(color);
    s.className = "etiqueta-color " + (valido ? color : "OTRO");
    s.textContent = valido ? NOMBRE[color] : (color || "—");
    td.append(s);
    return td;
  }

  // ---------------------------------------------------------
  // Control de la banda (interruptor físico + botón de la página)
  // ---------------------------------------------------------
  const boton = $("#boton-banda");
  let enviandoControl = false;

  boton.addEventListener("click", async () => {
    if (!st.datos || !st.datos.control || enviandoControl) return;
    const nuevo = !st.datos.control.encendida;
    enviandoControl = true;
    boton.disabled = true;
    try {
      if (MODO_DEMO) {
        st.datos.control.encendida = nuevo;
      } else {
        const r = await fetch("/api/control", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ encendida: nuevo }),
        });
        if (!r.ok) throw new Error("El servidor respondió " + r.status);
        const j = await r.json();
        st.datos.control = j.control;
      }
    } catch (e) {
      alertaControl("No se pudo cambiar el estado: " + e.message);
    } finally {
      enviandoControl = false;
      pintarControl();
    }
  });

  function alertaControl(texto) {
    const el = $("#control-estado");
    el.textContent = texto;
    el.dataset.estado = "detenida";
  }

  function pintarControl() {
    const d = st.datos;
    const estadoEl = $("#control-estado");
    const ctrl = d && d.control;

    if (!ctrl || st.errorServidor) {
      boton.disabled = true;
      boton.setAttribute("aria-checked", "false");
      $("#boton-texto").textContent = "Sin servidor";
      estadoEl.dataset.estado = "desconocido";
      estadoEl.textContent = st.errorServidor ? "Sin comunicación con el servidor" : "Consultando…";
      cond("web", "", "—");
      cond("fisico", "", "—");
      cond("calib", "", "—");
      return;
    }

    // Calibración del sensor
    const cal = d.calibracion || { version: 0, modo: false };
    const espCal = (d.esp32 || {}).calibracion_version;
    if (cal.modo) cond("calib", "alerta", "Calibrando en este momento");
    else if (!cal.version) cond("calib", "off", "Sin calibrar · abre «Calibrar sensor»");
    else if (espCal === cal.version) cond("calib", "ok", "Lista · versión " + cal.version);
    else cond("calib", "alerta", "Versión " + cal.version + " · el ESP32 aún no la confirma");

    boton.disabled = enviandoControl;
    boton.setAttribute("aria-checked", String(ctrl.encendida));
    $("#boton-texto").textContent = ctrl.encendida ? "Encendida" : "Apagada";
    cond("web", ctrl.encendida ? "ok" : "off",
      (ctrl.encendida ? "Encendido" : "Apagado") + (ctrl.cambio_iso ? " · desde las " + horaDeIso(ctrl.cambio_iso) : ""));

    const esp = d.esp32 || {};
    const enLinea = esp.estado === "en_linea";
    let fisico = null;
    if (!enLinea) cond("fisico", "alerta", "Sin dato (el ESP32 no está en línea)");
    else if (esp.interruptor_fisico === true) { fisico = true; cond("fisico", "ok", "En I (encendido)"); }
    else if (esp.interruptor_fisico === false) { fisico = false; cond("fisico", "off", "En O (apagado)"); }
    else cond("fisico", "alerta", "Sin dato del ESP32");

    if (cal.modo) {
      estadoEl.dataset.estado = "detenida";
      estadoEl.textContent = "Banda detenida: calibrando el sensor";
    } else if (!cal.version) {
      estadoEl.dataset.estado = "detenida";
      estadoEl.textContent = "Falta calibrar el sensor";
    } else if (!ctrl.encendida) {
      estadoEl.dataset.estado = "detenida";
      estadoEl.textContent = "Banda detenida desde la página";
    } else if (fisico === false) {
      estadoEl.dataset.estado = "detenida";
      estadoEl.textContent = "Banda detenida por el interruptor físico";
    } else if (fisico === true) {
      estadoEl.dataset.estado = "funcionando";
      estadoEl.textContent = "Banda habilitada · reconociendo colores";
    } else {
      estadoEl.dataset.estado = "desconocido";
      estadoEl.textContent = "Habilitada en la página · esperando al ESP32";
    }
  }

  // ---------------------------------------------------------
  // Slider de velocidad (0-100 %)
  // ---------------------------------------------------------
  const slider = $("#slider-velocidad");
  let arrastrando = false;
  let enviandoVelocidad = false;

  function mostrarValorSlider(v) {
    $("#velocidad-numero").textContent = v === null ? "—" : v;
    slider.style.setProperty("--pct", (v || 0) + "%");
  }

  slider.addEventListener("input", () => {
    arrastrando = true;
    mostrarValorSlider(Number(slider.value));
  });

  slider.addEventListener("change", async () => {
    const v = Number(slider.value);
    enviandoVelocidad = true;
    $("#velocidad-nota").textContent = "Enviando " + v + " % al ESP32…";
    try {
      if (MODO_DEMO) {
        st.datos.control.velocidad = v;
        st.datos.esp32.velocidad = v;
      } else {
        const r = await fetch("/api/control", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ velocidad: v }),
        });
        if (!r.ok) throw new Error("El servidor respondió " + r.status);
        st.datos.control = (await r.json()).control;
      }
    } catch (e) {
      $("#velocidad-nota").textContent = "No se pudo cambiar la velocidad: " + e.message;
    } finally {
      arrastrando = false;
      enviandoVelocidad = false;
      pintarVelocidad();
    }
  });

  function pintarVelocidad() {
    const d = st.datos;
    const nota = $("#velocidad-nota");
    if (!d || !d.control || st.errorServidor) {
      slider.disabled = true;
      if (!arrastrando) mostrarValorSlider(null);
      nota.textContent = st.errorServidor ? "Sin comunicación con el servidor" : "Consultando…";
      return;
    }
    slider.disabled = enviandoVelocidad;
    if (arrastrando || enviandoVelocidad) return;     // no mover el slider mientras lo usas

    const esp = d.esp32 || {};
    const elegida = d.control.velocidad;               // la que se puso en la página
    const real = esp.estado === "en_linea" ? esp.velocidad : null;   // la que usa el ESP32
    const valor = elegida !== null && elegida !== undefined ? elegida : real;

    mostrarValorSlider(valor === undefined ? null : valor);
    if (valor !== null && valor !== undefined) slider.value = valor;

    if (valor === null || valor === undefined) {
      nota.textContent = "Esperando al ESP32 para saber su velocidad actual";
    } else if (real !== null && real !== undefined && elegida !== null && real !== elegida) {
      nota.textContent = "Aplicando " + elegida + " % en el ESP32… (ahora va al " + real + " %)";
    } else if (valor === 0) {
      nota.textContent = "0 %: la banda no se mueve";
    } else if (elegida !== null && elegida !== undefined) {
      nota.textContent = "Elegida en la página" + (d.control.velocidad_iso ? " a las " + horaDeIso(d.control.velocidad_iso) : "")
        + (real !== null && real !== undefined ? " · el ESP32 trabaja al " + real + " %" : "");
    } else {
      nota.textContent = "Velocidad configurada en el ESP32 · mueve el slider para cambiarla";
    }
  }

  function cond(clave, estado, texto) {
    const li = $(`#cond-${clave}`);
    li.dataset.estado = estado;
    li.querySelector(".det").textContent = texto;
  }

  // ---------------------------------------------------------
  // E. Estado de servicios
  // ---------------------------------------------------------
  function pintarEstado() {
    const d = st.datos;

    if (MODO_DEMO) {
      ["servidor", "sheets", "esp32", "consulta"].forEach((k) => est(k, "alerta", "Modo demostración: no se consulta ningún servicio real"));
      return;
    }

    // Servidor
    if (st.errorServidor) est("servidor", "error", st.errorServidor + (st.ultimaOk ? ` · última respuesta ${horaCorta(st.ultimaOk)}` : ""));
    else if (d) est("servidor", "ok", `Responde correctamente · ${horaCorta(st.ultimaOk)}`);
    else est("servidor", "", "Comprobando…");

    if (!d) {
      est("sheets", "", "Sin información (no hay respuesta del servidor)");
      est("esp32", "", "Sin información");
      est("consulta", st.errorServidor ? "error" : "", st.errorServidor ? "No realizada" : "Comprobando…");
      return;
    }

    // Google Sheets
    const sh = d.sheets;
    const viejo = st.errorServidor ? " (dato anterior)" : "";
    if (sh.estado === "ok") est("sheets", "ok", `Acceso correcto · última lectura ${horaDeIso(sh.ultima_lectura_ok)}${sh.ultima_escritura_ok ? ` · última escritura ${horaDeIso(sh.ultima_escritura_ok)}` : ""}${viejo}`);
    else if (sh.estado === "sin_configurar") est("sheets", "alerta", sh.mensaje);
    else est("sheets", "error", sh.mensaje + (sh.ultima_lectura_ok ? ` · última lectura correcta ${horaDeIso(sh.ultima_lectura_ok)}` : ""));

    // ESP32
    const e = d.esp32;
    if (st.errorServidor) est("esp32", "", "Desconocido mientras no haya servidor");
    else if (e.estado === "en_linea") est("esp32", "ok", `En línea${e.ip ? " · " + e.ip : ""} · último contacto ${hace(e.ultimo_latido_iso)}${e.pendientes ? ` · ${e.pendientes} registro(s) por enviar` : ""}`);
    else if (e.estado === "sin_senal") est("esp32", "error", `Sin señal · último contacto ${horaDeIso(e.ultimo_latido_iso)}`);
    else est("esp32", "alerta", "Aún no se ha comunicado desde que inició el servidor");

    // Consulta de registros
    if (st.errorServidor) est("consulta", "error", `Falló · se conservan los datos de las ${horaCorta(st.ultimaOk)}`);
    else if (d.registros) est("consulta", "ok", `Correcta · ${d.total_registros} registro${d.total_registros === 1 ? "" : "s"} leído${d.total_registros === 1 ? "" : "s"}`);
    else est("consulta", "error", "No se pudieron leer los registros");
  }

  function est(clave, estado, texto) {
    const li = $(`#est-${clave}`);
    li.dataset.estado = estado;
    li.querySelector(".det").textContent = texto;
  }

  // ---------------------------------------------------------
  // Utilidades
  // ---------------------------------------------------------
  function horaCorta(fecha) {
    return fecha.toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  }
  function horaDeIso(iso) {
    if (!iso) return "—";
    return iso.slice(11, 19); // hora del servidor (America/Mexico_City)
  }
  function hace(iso) {
    if (!iso) return "—";
    const s = Math.max(0, Math.round((Date.now() + st.desfase - Date.parse(iso)) / 1000));
    if (s < 5) return "justo ahora";
    if (s < 60) return `hace ${s} s`;
    if (s < 3600) return `hace ${Math.floor(s / 60)} min`;
    return `a las ${horaDeIso(iso)}`;
  }
  function capital(t) { t = String(t).toLowerCase(); return t.charAt(0).toUpperCase() + t.slice(1); }
  function esc(t) { const d = document.createElement("div"); d.textContent = t == null ? "" : String(t); return d.innerHTML; }

  // ---------------------------------------------------------
  // Datos de DEMOSTRACIÓN (solo con ?demo=1). Nunca se mezclan con los reales.
  // ---------------------------------------------------------
  const demo = {
    regs: [],
    control: { encendida: true, cambio_iso: null, velocidad: null, velocidad_iso: null },
    cont: { ROJO: 0, AZUL: 0, VERDE: 0 },
    siguiente() {
      const ahora = new Date();
      if (this.regs.length === 0) {
        for (let i = 0; i < 14; i++) this.agregar(new Date(ahora - (14 - i) * 37000));
      } else if (this.control.encendida && Math.random() < 0.6) {
        this.agregar(ahora);
      }
      const reg = this.regs;
      const totales = { TOTAL: reg.length };
      COLORES.forEach((c) => (totales[c] = reg.filter((r) => r.color === c).length));
      const ult = reg[reg.length - 1];
      const iso = ahora.toISOString();
      return {
        servidor: { ok: true, hora: iso },
        control: this.control,
        calibracion: { modo: false, version: 1, fecha_iso: iso },
        sheets: { estado: "ok", mensaje: "Demostración", ultima_lectura_ok: iso, ultima_escritura_ok: iso },
        esp32: { estado: "en_linea", ultimo_latido_iso: iso, ip: "demo", estado_banda: "EN MARCHA",
                 ultimo_color: ult.color, ultima_deteccion_iso: ult._iso, pendientes: 0,
                 interruptor_fisico: true, velocidad: this.control.velocidad ?? 10,
                 calibracion_version: 1 },
        registros: reg.slice().reverse(),
        total_registros: reg.length,
        totales,
        ultimo_registro: ult,
      };
    },
    agregar(fecha) {
      const color = COLORES[Math.floor(Math.random() * 3)];
      this.cont[color] += 1;
      const p = (n) => String(n).padStart(2, "0");
      this.regs.push({
        id: this.regs.length + 1, color, cantidad: this.cont[color],
        fecha: `${p(fecha.getDate())}/${p(fecha.getMonth() + 1)}/${fecha.getFullYear()}`,
        hora: `${p(fecha.getHours())}:${p(fecha.getMinutes())}:${p(fecha.getSeconds())}`,
        _iso: fecha.toISOString(),
      });
    },
  };

  consultar();
})();
