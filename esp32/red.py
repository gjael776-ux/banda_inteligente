# =====================================================================
# red.py — Envío opcional de registros a la página de monitoreo (Flask)
# Solo se usa si USAR_WIFI = True en config.py.
# La clasificación nunca espera al WiFi: los registros se guardan en cola.
# =====================================================================

import time
import network
import config

try:
    import urequests as requests
except ImportError:
    import requests

INTERVALO_LATIDO_MS = 10000
REINTENTO_MS = 5000
MAX_PENDIENTES = 30


class Red:
    def __init__(self):
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        self.pendientes = []
        self.ultimo_latido = time.ticks_ms()
        self.proximo_envio = time.ticks_ms()
        self.ultimo_intento = 0

    def conectar(self, espera_ms=10000):
        self.ultimo_intento = time.ticks_ms()
        if self.wlan.isconnected():
            return True
        try:
            self.wlan.connect(config.WIFI_SSID, config.WIFI_CLAVE)
        except OSError:
            pass
        inicio = time.ticks_ms()
        while espera_ms and not self.wlan.isconnected() \
                and time.ticks_diff(time.ticks_ms(), inicio) < espera_ms:
            time.sleep_ms(200)
        return self.wlan.isconnected()

    def registrar(self, color, cantidad):
        if len(self.pendientes) < MAX_PENDIENTES:
            self.pendientes.append({"color": color, "cantidad": cantidad, "t": time.ticks_ms()})

    def _post(self, ruta, datos):
        cab = {"Content-Type": "application/json", "X-Clave": config.CLAVE_SERVIDOR}
        r = None
        try:
            try:
                r = requests.post(config.SERVIDOR + ruta, json=datos, headers=cab, timeout=3)
            except TypeError:
                r = requests.post(config.SERVIDOR + ruta, json=datos, headers=cab)
            return r.status_code
        except Exception as e:
            print("HTTP:", e)
            return 0
        finally:
            if r:
                r.close()

    def atender(self, estado_banda, ultimo_color, momento_color):
        """Llamar solo cuando no hay compuertas por moverse pronto (puede tardar ~1 s)."""
        ahora = time.ticks_ms()
        if not self.wlan.isconnected():
            if time.ticks_diff(ahora, self.ultimo_intento) > 15000:
                self.conectar(0)
            return

        if self.pendientes and time.ticks_diff(ahora, self.proximo_envio) >= 0:
            reg = self.pendientes[0]
            codigo = self._post("/api/registro", {
                "color": reg["color"], "cantidad": reg["cantidad"],
                "retraso_s": time.ticks_diff(time.ticks_ms(), reg["t"]) / 1000,
            })
            if codigo in (201, 400, 401):
                self.pendientes.pop(0)
            else:
                self.proximo_envio = time.ticks_add(time.ticks_ms(), REINTENTO_MS)
            return

        if time.ticks_diff(ahora, self.ultimo_latido) >= INTERVALO_LATIDO_MS:
            self.ultimo_latido = ahora
            hace = time.ticks_diff(ahora, momento_color) / 1000 if momento_color is not None else None
            self._post("/api/latido", {
                "estado": estado_banda, "ultimo_color": ultimo_color or "",
                "hace_s": hace, "pendientes": len(self.pendientes),
            })
