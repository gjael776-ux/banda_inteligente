"""
app.py — Servidor Flask de la Banda Inteligente

Función: intermediario entre el ESP32, Google Sheets y la página de monitoreo.

Rutas:
    GET  /               -> página de monitoreo
    GET  /calibracion    -> página para calibrar el sensor de color
    GET  /api/datos      -> datos para la página (registros, totales y estados)
    POST /api/registro   -> el ESP32 envía cada objeto clasificado
    POST /api/latido     -> el ESP32 avisa cada ~10 s que sigue encendido
    GET  /api/control    -> el ESP32 pregunta si la banda está encendida desde la página
    POST /api/control    -> el botón de la página enciende / apaga la banda
                            y el slider cambia la velocidad (0-100 %)

La banda solo funciona si el interruptor físico (GPIO23) Y el botón de la
página están encendidos. Si cualquiera de los dos se apaga, la banda se detiene.

Ejecutar:
    python app.py
    (abre http://localhost:5000 ; desde otro dispositivo usa la IP de tu PC)
"""

import json
import os
import threading
import time
from datetime import datetime

from flask import Flask, jsonify, render_template, request

from google_sheets import (
    COLORES_VALIDOS,
    ZONA_HORARIA,
    GoogleSheets,
    SheetsNoConfigurado,
)

# ------------------------------------------------------------------
# CONFIGURACIÓN
# ------------------------------------------------------------------
PUERTO = int(os.environ.get("PORT", 5000))   # Render asigna el puerto con la variable PORT
CLAVE_ESP32 = os.environ.get("CLAVE_ESP32", "banda2026")     # debe coincidir con CLAVE en esp32/main.py
CACHE_SEGUNDOS = 4            # evita consultar Sheets en cada petición de la página
LATIDO_VIGENTE_S = 25         # si no hay latido en este tiempo, el ESP32 se considera sin señal
MAX_REGISTROS_PAGINA = 100    # filas que se mandan a la tabla

app = Flask(__name__)
sheets = GoogleSheets()

# ------------------------------------------------------------------
# Estado en memoria (no se guarda en Sheets)
# ------------------------------------------------------------------
_lock = threading.Lock()
_cache = {"momento": 0.0, "registros": None}
_estado_sheets = {
    "estado": "desconocido",      # ok | sin_configurar | error | desconocido
    "mensaje": "Aún no se ha consultado Google Sheets.",
    "ultima_lectura_ok": None,
    "ultima_escritura_ok": None,
}
_esp32 = {
    "ultimo_latido": None,        # time.time()
    "ultimo_latido_iso": None,
    "ip": None,
    "estado_banda": None,         # texto que reporta el ESP32 (ej. "EN MARCHA")
    "ultimo_color": None,
    "ultima_deteccion_iso": None,
    "pendientes": None,           # registros que el ESP32 aún no ha podido enviar
    "interruptor_fisico": None,   # True = interruptor en I, False = en O, None = sin dato
    "velocidad": None,            # velocidad (%) con la que está trabajando el ESP32
    "calibracion_version": None,  # versión de calibración que usa el ESP32 (0 = sin calibrar)
}

# Botón de encendido/apagado de la página (en memoria; al iniciar app.py queda ENCENDIDO,
# así la banda depende solo del interruptor físico hasta que alguien la apague aquí)
_control = {
    "encendida": True,
    "cambio_iso": None,
    "velocidad": None,               # None = el ESP32 usa su propia VELOCIDAD hasta mover el slider
    "velocidad_iso": None,
    "ultima_consulta_esp32": None,   # cuándo preguntó el ESP32 por última vez
}


# ------------------------------------------------------------------
# Calibración del sensor desde la página (/calibracion)
# Se guarda en calibracion.json para que no se pierda al reiniciar app.py
# ------------------------------------------------------------------
COLORES_CALIBRACION = ("ROJO", "AZUL", "VERDE")
ARCHIVO_CALIBRACION = os.path.join(os.path.dirname(os.path.abspath(__file__)), "calibracion.json")


def _cargar_calibracion():
    try:
        with open(ARCHIVO_CALIBRACION, encoding="utf-8") as f:
            datos = json.load(f)
        if all(c in datos.get("colores", {}) for c in COLORES_CALIBRACION):
            return datos
    except (OSError, ValueError):
        pass
    return None


_calib = {
    "modo": False,                                    # True = banda detenida para calibrar
    "medidas": {c: None for c in COLORES_CALIBRACION},
    "comando": None,                                  # {"id", "color", "estado", "error"}
    "siguiente_id": 1,
    "guardada": _cargar_calibracion(),                # {"colores", "version", "fecha_iso"}
}


def _ahora_iso():
    return datetime.now(ZONA_HORARIA).isoformat(timespec="seconds")


def _clave_valida():
    return request.headers.get("X-Clave", "") == CLAVE_ESP32


# ------------------------------------------------------------------
# Lectura de registros con caché
# ------------------------------------------------------------------
def _obtener_registros():
    """Devuelve la lista de registros o None si Sheets no está disponible."""
    with _lock:
        if _cache["registros"] is not None and time.time() - _cache["momento"] < CACHE_SEGUNDOS:
            return _cache["registros"]

    try:
        registros = sheets.leer_registros()
    except SheetsNoConfigurado as e:
        _estado_sheets.update(estado="sin_configurar", mensaje=str(e))
        return None
    except Exception as e:
        _estado_sheets.update(estado="error", mensaje=f"No se pudo leer la hoja: {type(e).__name__}: {e}")
        app.logger.warning("Error leyendo Sheets: %s", e)
        return None

    _estado_sheets.update(
        estado="ok",
        mensaje="Lectura correcta de la hoja.",
        ultima_lectura_ok=_ahora_iso(),
    )
    with _lock:
        _cache["registros"] = registros
        _cache["momento"] = time.time()
    return registros


def _invalidar_cache():
    with _lock:
        _cache["momento"] = 0.0


# ------------------------------------------------------------------
# Rutas
# ------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/datos")
def api_datos():
    registros = _obtener_registros()

    with _lock:
        guardada = _calib["guardada"]
        resumen_calib = {
            "modo": _calib["modo"],
            "version": guardada["version"] if guardada else 0,
            "fecha_iso": guardada["fecha_iso"] if guardada else None,
        }
    respuesta = {
        "servidor": {"ok": True, "hora": _ahora_iso()},
        "control": _estado_control(),
        "calibracion": resumen_calib,
        "sheets": dict(_estado_sheets),
        "esp32": _estado_esp32(),
        "registros": None,
        "total_registros": None,
        "totales": None,
        "ultimo_registro": None,
    }

    if registros is not None:
        validos = [r for r in registros if r["color"] in COLORES_VALIDOS]
        totales = {c: sum(1 for r in validos if r["color"] == c) for c in COLORES_VALIDOS}
        totales["TOTAL"] = len(validos)
        respuesta.update(
            registros=list(reversed(registros))[:MAX_REGISTROS_PAGINA],  # más reciente primero
            total_registros=len(registros),
            totales=totales,
            ultimo_registro=registros[-1] if registros else None,
        )

    return jsonify(respuesta)


@app.route("/api/registro", methods=["POST"])
def api_registro():
    if not _clave_valida():
        return jsonify(ok=False, error="Clave incorrecta"), 401

    datos = request.get_json(silent=True) or {}
    color = str(datos.get("color", "")).strip().upper()
    if color not in COLORES_VALIDOS:
        return jsonify(ok=False, error=f"Color inválido: {color!r}"), 400

    try:
        cantidad = int(datos.get("cantidad", 1))
        retraso_s = float(datos.get("retraso_s", 0))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="cantidad o retraso_s no son numéricos"), 400

    _registrar_contacto_esp32()

    try:
        nuevo = sheets.agregar_registro(color, cantidad, retraso_s)
    except SheetsNoConfigurado as e:
        _estado_sheets.update(estado="sin_configurar", mensaje=str(e))
        return jsonify(ok=False, error=str(e)), 503
    except Exception as e:
        _estado_sheets.update(estado="error", mensaje=f"No se pudo escribir en la hoja: {type(e).__name__}: {e}")
        app.logger.warning("Error escribiendo en Sheets: %s", e)
        return jsonify(ok=False, error="Google Sheets no disponible"), 503

    _estado_sheets.update(estado="ok", mensaje="Escritura correcta en la hoja.", ultima_escritura_ok=_ahora_iso())
    _invalidar_cache()
    return jsonify(ok=True, registro=nuevo), 201


@app.route("/api/latido", methods=["POST"])
def api_latido():
    if not _clave_valida():
        return jsonify(ok=False, error="Clave incorrecta"), 401

    datos = request.get_json(silent=True) or {}
    _registrar_contacto_esp32()
    with _lock:
        _esp32["estado_banda"] = str(datos.get("estado", ""))[:24] or None
        color = str(datos.get("ultimo_color", "")).upper()
        if color in COLORES_VALIDOS:
            try:
                hace = float(datos.get("hace_s", 0) or 0)
            except (TypeError, ValueError):
                hace = 0
            _esp32["ultimo_color"] = color
            _esp32["ultima_deteccion_iso"] = datetime.fromtimestamp(
                time.time() - max(0, hace), ZONA_HORARIA
            ).isoformat(timespec="seconds")
        try:
            _esp32["pendientes"] = int(datos.get("pendientes", 0))
        except (TypeError, ValueError):
            _esp32["pendientes"] = None
        try:
            _esp32["velocidad"] = int(datos["velocidad"]) if datos.get("velocidad") is not None else None
        except (TypeError, ValueError):
            _esp32["velocidad"] = None
        try:
            _esp32["calibracion_version"] = int(datos.get("calibracion_version") or 0)
        except (TypeError, ValueError):
            _esp32["calibracion_version"] = 0
        fisico = datos.get("interruptor")
        _esp32["interruptor_fisico"] = fisico if isinstance(fisico, bool) else None
    return jsonify(ok=True, encendida=_control["encendida"])


# ------------------------------------------------------------------
# Botón de encendido / apagado de la banda
# ------------------------------------------------------------------
def _estado_control():
    with _lock:
        return dict(_control)


@app.route("/api/control", methods=["GET"])
def api_control_consultar():
    """El ESP32 pregunta ~cada segundo si la página permite que la banda funcione."""
    with _lock:
        _control["ultima_consulta_esp32"] = _ahora_iso()
        if _control["velocidad"] is not None:
            # El ESP32 aplica la velocidad en cuanto la recibe
            _esp32["velocidad"] = _control["velocidad"]
        cmd = _calib["comando"]
        comando = None
        if _calib["modo"] and cmd and cmd["estado"] in ("pendiente", "midiendo"):
            comando = {"id": cmd["id"], "color": cmd["color"]}
            cmd["estado"] = "midiendo"
        guardada = _calib["guardada"]
        return jsonify(
            encendida=_control["encendida"],
            velocidad=_control["velocidad"],
            calibrando=_calib["modo"],
            comando=comando,
            calibracion_version=guardada["version"] if guardada else 0,
        )


@app.route("/api/control", methods=["POST"])
def api_control_cambiar():
    """El botón de la página enciende/apaga la banda y el slider cambia la velocidad.
    Recibe {"encendida": true/false} y/o {"velocidad": 0-100}."""
    datos = request.get_json(silent=True) or {}
    tiene_encendida = isinstance(datos.get("encendida"), bool)
    tiene_velocidad = "velocidad" in datos
    if not (tiene_encendida or tiene_velocidad):
        return jsonify(ok=False, error="Envía 'encendida' (true/false) o 'velocidad' (0-100)"), 400
    if tiene_velocidad:
        try:
            velocidad = int(datos["velocidad"])
        except (TypeError, ValueError):
            return jsonify(ok=False, error="'velocidad' debe ser un número de 0 a 100"), 400
        if not 0 <= velocidad <= 100:
            return jsonify(ok=False, error="'velocidad' debe estar entre 0 y 100"), 400
    with _lock:
        if tiene_encendida:
            _control["encendida"] = datos["encendida"]
            _control["cambio_iso"] = _ahora_iso()
        if tiene_velocidad:
            _control["velocidad"] = velocidad
            _control["velocidad_iso"] = _ahora_iso()
    if tiene_encendida:
        app.logger.info("Banda %s desde la página", "ENCENDIDA" if datos["encendida"] else "APAGADA")
    if tiene_velocidad:
        app.logger.info("Velocidad cambiada a %s %% desde la página", velocidad)
    return jsonify(ok=True, control=_estado_control())


# ------------------------------------------------------------------
# Calibración
# ------------------------------------------------------------------
@app.route("/calibracion")
def pagina_calibracion():
    return render_template("calibracion.html")


@app.route("/api/calibracion", methods=["GET"])
def api_calibracion_estado():
    """Estado completo para la página de calibración."""
    with _lock:
        datos = {
            "modo": _calib["modo"],
            "medidas": dict(_calib["medidas"]),
            "comando": dict(_calib["comando"]) if _calib["comando"] else None,
            "guardada": _calib["guardada"],
        }
    datos["esp32"] = _estado_esp32()
    datos["servidor"] = {"ok": True, "hora": _ahora_iso()}
    return jsonify(datos)


@app.route("/api/calibracion/modo", methods=["POST"])
def api_calibracion_modo():
    """Entrar o salir del modo calibración (la banda se detiene mientras dura)."""
    activo = (request.get_json(silent=True) or {}).get("activo")
    if not isinstance(activo, bool):
        return jsonify(ok=False, error="Falta 'activo' (true/false)"), 400
    with _lock:
        _calib["modo"] = activo
        _calib["comando"] = None
        if activo:
            _calib["medidas"] = {c: None for c in COLORES_CALIBRACION}
    return jsonify(ok=True)


@app.route("/api/calibracion/medir", methods=["POST"])
def api_calibracion_medir():
    """La página pide al ESP32 medir el cubo que está bajo el sensor."""
    color = str((request.get_json(silent=True) or {}).get("color", "")).upper()
    if color not in COLORES_CALIBRACION:
        return jsonify(ok=False, error="Color inválido"), 400
    with _lock:
        if not _calib["modo"]:
            return jsonify(ok=False, error="Primero inicia la calibración"), 409
        cmd = _calib["comando"]
        if cmd and cmd["estado"] in ("pendiente", "midiendo"):
            return jsonify(ok=False, error="Espera a que termine la medición de " + cmd["color"]), 409
        _calib["comando"] = {"id": _calib["siguiente_id"], "color": color, "estado": "pendiente", "error": None}
        _calib["siguiente_id"] += 1
    return jsonify(ok=True)


@app.route("/api/calibracion/medida", methods=["POST"])
def api_calibracion_medida():
    """El ESP32 entrega el resultado de una medición."""
    if not _clave_valida():
        return jsonify(ok=False, error="Clave incorrecta"), 401
    datos = request.get_json(silent=True) or {}
    _registrar_contacto_esp32()
    with _lock:
        cmd = _calib["comando"]
        if not cmd or cmd["id"] != datos.get("id"):
            return jsonify(ok=False, error="Medición no solicitada o ya reemplazada"), 409
        if datos.get("error"):
            cmd.update(estado="error", error=str(datos["error"])[:80])
            return jsonify(ok=True)
        valores = datos.get("valores")
        try:
            valores = [int(x) for x in valores][:4]
            assert len(valores) == 4
        except Exception:
            cmd.update(estado="error", error="Lectura inválida")
            return jsonify(ok=False, error="Lectura inválida"), 400
        _calib["medidas"][cmd["color"]] = valores
        cmd["estado"] = "listo"
    return jsonify(ok=True)


@app.route("/api/calibracion/guardar", methods=["POST"])
def api_calibracion_guardar():
    """Guarda las 3 medidas como la calibración oficial y sale del modo calibración."""
    with _lock:
        medidas = _calib["medidas"]
        faltan = [c for c in COLORES_CALIBRACION if not medidas.get(c)]
        if faltan:
            return jsonify(ok=False, error="Falta medir: " + ", ".join(faltan)), 400
        version = (_calib["guardada"]["version"] if _calib["guardada"] else 0) + 1
        guardada = {"colores": dict(medidas), "version": version, "fecha_iso": _ahora_iso()}
        try:
            with open(ARCHIVO_CALIBRACION, "w", encoding="utf-8") as f:
                json.dump(guardada, f, indent=2)
        except OSError as e:
            app.logger.warning("No se pudo guardar calibracion.json: %s", e)
        _calib["guardada"] = guardada
        _calib["modo"] = False
        _calib["comando"] = None
    app.logger.info("Calibración guardada (versión %s)", version)
    return jsonify(ok=True, guardada=guardada)


@app.route("/api/calibracion/actual", methods=["GET"])
def api_calibracion_actual():
    """El ESP32 descarga la calibración guardada."""
    with _lock:
        g = _calib["guardada"]
    if not g:
        return jsonify(colores=None, version=0)
    return jsonify(colores=g["colores"], version=g["version"])


def _registrar_contacto_esp32():
    with _lock:
        _esp32["ultimo_latido"] = time.time()
        _esp32["ultimo_latido_iso"] = _ahora_iso()
        _esp32["ip"] = request.remote_addr


def _estado_esp32():
    with _lock:
        e = dict(_esp32)
    if e["ultimo_latido"] is None:
        estado, hace = "nunca", None
    else:
        hace = round(time.time() - e["ultimo_latido"])
        estado = "en_linea" if hace <= LATIDO_VIGENTE_S else "sin_senal"
    e.pop("ultimo_latido")
    e.update(estado=estado, segundos_desde_latido=hace)
    return e


if __name__ == "__main__":
    ok, motivo = sheets.configurado()
    print("Google Sheets:", "configurado" if ok else f"NO configurado -> {motivo}")
    print(f"Abre http://localhost:{PUERTO}  (o http://<IP-de-tu-PC>:{PUERTO} desde otro dispositivo)")
    app.run(host="0.0.0.0", port=PUERTO, debug=False, threaded=True)
