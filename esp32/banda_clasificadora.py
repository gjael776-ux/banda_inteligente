
from machine import Pin, PWM, I2C, time_pulse_us
import time
import network
import json

try:
    import urequests as requests
except ImportError:
    import requests

# ---------------------------------------------------------------------
# PINES (los mismos de CONEXIONES.md)
# ---------------------------------------------------------------------
PIN_S0, PIN_S1, PIN_S2, PIN_S3, PIN_OUT = 32, 33, 25, 26, 35
PIN_ENA, PIN_IN1, PIN_IN2 = 27, 16, 17
PIN_SERVO_AZUL, PIN_SERVO_ROJO = 18, 19
PIN_INTERRUPTOR = 23
PIN_SDA, PIN_SCL = 21, 22              # pantalla LCD I2C

# ---------------------------------------------------------------------
# AJUSTES
# ---------------------------------------------------------------------
# Velocidad inicial (% de PWM del motor amarillo, 0-100).
# Cuando muevas el slider de la página, el ESP32 usa la velocidad de la página.
VELOCIDAD = 10

# Impulso de arranque: a velocidades bajas el motor TT no arranca solo.
IMPULSO_ARRANQUE = 20          # % durante un instante al arrancar
TIEMPO_IMPULSO_MS = 150
SENTIDO_INVERTIDO = True       # probado: la banda avanzaba al revés
INTERRUPTOR_INVERTIDO = False  # True si en "I" el programa dice APAGADO

# Ángulos de los servos (probados con ambos_ciclo.py):
# ABIERTA = 90° (brazo paralelo a la banda), CERRADA = 0° (brazo cruzado hacia adentro).
AZUL_ABIERTA, AZUL_CERRADA = 90, 45
ROJO_ABIERTA, ROJO_CERRADA = 90, 45

# ESPERA_SERVO_MS: tiempo para que el servo termine de moverse
# ANTES de encender el motor amarillo.
ESPERA_SERVO_MS = 1000         # 1 s: el servo llega a su posición y LUEGO arranca la banda

# TIEMPO_AVANCE_MS: cuánto avanza la banda después de leer el color.
# El servo se queda cruzado TODO este tiempo: si el brazo no alcanzó a
# lanzar el cubo, el movimiento de la banda lo empuja por el brazo.
# Al terminar, la banda se detiene y el servo regresa a 90°.
#   Si la banda se detiene ANTES de que el cubo caiga -> súbelo
#   Si la banda sigue mucho tiempo con el cubo ya caído -> bájalo
TIEMPO_AVANCE_MS = {"AZUL": 4000, "ROJO": 5000, "VERDE": 6000}   # 6 s para todos


# ---------------------------------------------------------------------
# RED: WiFi y servidor de la página (app.py en tu laptop)
# ---------------------------------------------------------------------
USAR_WIFI = True
WIFI_SSID = "ESP32"
WIFI_CLAVE = "12345678"
# IP de la laptop donde corre app.py. Debe ser la del adaptador Wi-Fi
# (en "ipconfig": "Adaptador de LAN inalámbrica Wi-Fi" -> Dirección IPv4).
SERVIDOR = "http://192.168.3.182:5000"     # VERIFICAR (ver instrucciones)
CLAVE_SERVIDOR = "banda2026"              # igual que CLAVE_ESP32 en app.py
INTERVALO_LATIDO_MS = 10000               # aviso "sigo encendido" a la página

# Botón de encendido/apagado de la página: la banda solo funciona si el
# interruptor físico (GPIO23) Y el botón de la página están encendidos.
CONTROL_WEB = True                        # False = ignorar el botón de la página
INTERVALO_CONTROL_MS = 1000               # cada cuánto pregunta al servidor (1 s)

UMBRAL_OBJETO = 0.35           # el canal claro sube 35 % sobre la banda = hay cubo
DISTANCIA_MAXIMA = 0.12        # tolerancia para reconocer un color
LECTURAS_IGUALES = 3           # lecturas iguales seguidas para confirmar el color
ERRORES_PARA_ALARMA = 5        # lecturas fallidas seguidas = ERROR DE SENSOR

# Valores de color de TUS cubos. Déjalo en None la primera vez:
# el programa te guiará para medirlos y te imprimirá la línea para pegar aquí.
COLORES = None    # se llena con la calibración hecha en la página (no se edita aquí)
ARCHIVO_CALIBRACION = "calibracion.json"   # el ESP32 la guarda en su memoria


# ---------------------------------------------------------------------
# INICIALIZACIÓN
# ---------------------------------------------------------------------
s0 = Pin(PIN_S0, Pin.OUT, value=1)     # escala 20 %: S0 = 1, S1 = 0
s1 = Pin(PIN_S1, Pin.OUT, value=0)
s2 = Pin(PIN_S2, Pin.OUT)
s3 = Pin(PIN_S3, Pin.OUT)
salida_sensor = Pin(PIN_OUT, Pin.IN)

ena = PWM(Pin(PIN_ENA), freq=1000, duty_u16=0)
in1 = Pin(PIN_IN1, Pin.OUT, value=0)
in2 = Pin(PIN_IN2, Pin.OUT, value=0)

interruptor = Pin(PIN_INTERRUPTOR, Pin.IN, Pin.PULL_UP)

contador = {"ROJO": 0, "AZUL": 0, "VERDE": 0}


# ---------------------------------------------------------------------
# PANTALLA LCD 16x2 (módulo I2C PCF8574) — controlador incluido
# ---------------------------------------------------------------------
class Pantalla:
    LUZ, RS, EN = 0x08, 0x01, 0x04

    def __init__(self):
        self.ok = False
        self.lineas = [None, None]
        try:
            self.i2c = I2C(0, scl=Pin(PIN_SCL), sda=Pin(PIN_SDA), freq=100000)
            encontrados = self.i2c.scan()
            if not encontrados:
                print("AVISO: no se encontro la pantalla LCD (se sigue sin ella)")
                return
            self.dir = encontrados[0]
            self._iniciar()
            self.ok = True
        except Exception as e:
            print("AVISO: pantalla LCD no disponible:", e)

    def _escribir(self, dato):
        self.i2c.writeto(self.dir, bytes([dato | self.LUZ]))

    def _mitad(self, dato, modo=0):
        d = (dato & 0xF0) | modo
        self._escribir(d)
        self._escribir(d | self.EN)
        time.sleep_us(1)
        self._escribir(d & ~self.EN)
        time.sleep_us(50)

    def _comando(self, c):
        self._mitad(c)
        self._mitad(c << 4)

    def _iniciar(self):
        time.sleep_ms(50)
        for _ in range(3):
            self._mitad(0x30)
            time.sleep_ms(5)
        self._mitad(0x20)          # modo 4 bits
        self._comando(0x28)        # 2 líneas
        self._comando(0x0C)        # encendida, sin cursor
        self._comando(0x06)
        self._comando(0x01)        # limpiar
        time.sleep_ms(3)

    def mostrar(self, linea1, linea2=""):
        """Escribe las 2 líneas (máx. 16 caracteres, sin acentos). Solo si cambian."""
        for fila, texto in ((0, linea1), (1, linea2)):
            texto = (str(texto) + " " * 16)[:16]
            if texto == self.lineas[fila]:
                continue
            self.lineas[fila] = texto
            if not self.ok:
                continue
            try:
                self._comando(0x80 | (0x40 if fila else 0x00))
                for ch in texto:
                    o = ord(ch)
                    self._mitad(o if o < 128 else 0x3F, self.RS)
                    self._mitad((o if o < 128 else 0x3F) << 4, self.RS)
            except Exception as e:
                print("Error LCD:", e)


pantalla = Pantalla()


def conteo():
    return "R:{} A:{} V:{}".format(contador["ROJO"], contador["AZUL"], contador["VERDE"])


# ---------------------------------------------------------------------
# WIFI Y ENVÍO A LA PÁGINA (solo con la banda DETENIDA)
# ---------------------------------------------------------------------
wlan = network.WLAN(network.STA_IF)
pendientes = []                 # registros que aún no se han podido enviar
ultimo_latido = 0
ultimo_color = None
momento_color = None


def conectar_wifi(espera_ms=12000):
    if not USAR_WIFI:
        return False
    wlan.active(True)
    if wlan.isconnected():
        return True
    try:
        wlan.connect(WIFI_SSID, WIFI_CLAVE)
    except OSError:
        pass
    inicio = time.ticks_ms()
    while not wlan.isconnected() and time.ticks_diff(time.ticks_ms(), inicio) < espera_ms:
        time.sleep_ms(200)
    return wlan.isconnected()


def _post(ruta, datos):
    """Devuelve el código HTTP, o 0 si no hubo respuesta."""
    if not (USAR_WIFI and wlan.isconnected()):
        return 0
    cabeceras = {"Content-Type": "application/json", "X-Clave": CLAVE_SERVIDOR}
    r = None
    try:
        try:
            r = requests.post(SERVIDOR + ruta, json=datos, headers=cabeceras, timeout=4)
        except TypeError:                      # versiones sin 'timeout'
            r = requests.post(SERVIDOR + ruta, json=datos, headers=cabeceras)
        return r.status_code
    except Exception as e:
        print("  Servidor no disponible:", e)
        return 0
    finally:
        if r:
            r.close()


def enviar_pendientes():
    """Envía a la página los registros guardados. True si todo se envió."""
    while pendientes:
        reg = pendientes[0]
        codigo = _post("/api/registro", {
            "color": reg["color"],
            "cantidad": reg["cantidad"],
            "retraso_s": time.ticks_diff(time.ticks_ms(), reg["t"]) / 1000,
        })
        if codigo == 201:
            pendientes.pop(0)
            print("  Registro enviado a Google Sheets:", reg["color"])
        elif codigo in (400, 401):
            print("  Registro rechazado por el servidor ({}), se descarta".format(codigo))
            pendientes.pop(0)
        else:
            if codigo == 503:
                print("  El servidor responde, pero Google Sheets no esta disponible")
            return False
    return True


# ---------------------------------------------------------------------
# BOTÓN DE LA PÁGINA (encendido / apagado de la banda)
# ---------------------------------------------------------------------
web_encendida = True          # último estado recibido de la página
calibrando_web = False        # True mientras la página está en "modo calibración"
comando_pendiente = None      # medición pedida desde la página {"id":..., "color":...}
version_calibracion = 0       # versión de la calibración que usa el ESP32
ultimo_comando_id = None
ultimo_control = 0
espera_control_ms = INTERVALO_CONTROL_MS


def consultar_control():
    """Pregunta a la página si la banda está encendida (máximo 1 vez por segundo).
    Si no hay conexión se conserva el último estado conocido."""
    global web_encendida, ultimo_control, espera_control_ms, VELOCIDAD
    global calibrando_web, comando_pendiente
    if not (USAR_WIFI and CONTROL_WEB):
        return True
    ahora = time.ticks_ms()
    if time.ticks_diff(ahora, ultimo_control) < espera_control_ms:
        return web_encendida
    ultimo_control = ahora
    if not wlan.isconnected():
        return web_encendida
    r = None
    try:
        try:
            r = requests.get(SERVIDOR + "/api/control", timeout=1.5)
        except TypeError:
            r = requests.get(SERVIDOR + "/api/control")
        if r.status_code == 200:
            datos = r.json()
            # Velocidad elegida con el slider de la página (None = no se ha movido)
            vel = datos.get("velocidad")
            if vel is not None and int(vel) != VELOCIDAD:
                VELOCIDAD = max(0, min(100, int(vel)))
                print("PAGINA: velocidad ->", VELOCIDAD, "%")
                if motor_en_marcha:            # si la banda va avanzando, se aplica al instante
                    _pwm(VELOCIDAD)
            # Calibración desde la página
            calibrando_web = bool(datos.get("calibrando", False))
            cmd = datos.get("comando")
            if cmd and cmd.get("id") != ultimo_comando_id:
                comando_pendiente = cmd
            v_web = datos.get("calibracion_version") or 0
            if v_web and v_web != version_calibracion:
                descargar_calibracion()
            nuevo = bool(datos.get("encendida", True))
            if nuevo != web_encendida:
                print("PAGINA: banda", "ENCENDIDA" if nuevo else "APAGADA")
            web_encendida = nuevo
            espera_control_ms = INTERVALO_CONTROL_MS
    except Exception as e:
        # Servidor sin respuesta: esperar más antes de reintentar para no frenar la banda
        espera_control_ms = 5000
    finally:
        if r:
            r.close()
    return web_encendida


def latido(estado, forzar=False):
    """Avisa a la página que el ESP32 sigue encendido y en qué estado está."""
    global ultimo_latido
    if not USAR_WIFI:
        return
    ahora = time.ticks_ms()
    if not forzar and time.ticks_diff(ahora, ultimo_latido) < INTERVALO_LATIDO_MS:
        return
    ultimo_latido = ahora
    if not wlan.isconnected():
        conectar_wifi(0)                       # pide reconectar sin esperar
        return
    hace = time.ticks_diff(ahora, momento_color) / 1000 if momento_color is not None else None
    _post("/api/latido", {
        "estado": estado,
        "interruptor": interruptor_fisico(),
        "velocidad": VELOCIDAD,
        "calibracion_version": version_calibracion if COLORES else 0,
        "ultimo_color": ultimo_color or "",
        "hace_s": hace,
        "pendientes": len(pendientes),
    })
    if pendientes:
        enviar_pendientes()


# ---------------------------------------------------------------------
# MOTOR
# ---------------------------------------------------------------------
motor_en_marcha = False


def _pwm(porcentaje):
    ena.duty_u16(int(65535 * max(0, min(porcentaje, 100)) // 100))


def motor_avanzar():
    global motor_en_marcha
    motor_en_marcha = True
    adelante = not SENTIDO_INVERTIDO
    in1.value(1 if adelante else 0)
    in2.value(0 if adelante else 1)
    if 0 < VELOCIDAD < IMPULSO_ARRANQUE:  # empujón corto para que arranque
        _pwm(IMPULSO_ARRANQUE)
        time.sleep_ms(TIEMPO_IMPULSO_MS)
    _pwm(VELOCIDAD)


def motor_detener():
    global motor_en_marcha
    motor_en_marcha = False
    ena.duty_u16(0)
    in1.value(0)
    in2.value(0)


# ---------------------------------------------------------------------
# COMPUERTAS (cada servo es independiente)
# ---------------------------------------------------------------------
class Compuerta:
    """Servo con movimientos programados: no bloquea, la banda y el sensor siguen trabajando."""

    def __init__(self, nombre, pin, abierta, cerrada):
        self.nombre = nombre
        self.servo = PWM(Pin(pin), freq=50)
        self.abierta = abierta
        self.cerrada = cerrada
        self.programados = []            # [(cerrar_en_ms, abrir_en_ms)] uno por cubo
        self.esta_cerrada = False
        self._mover(self.abierta)

    def _mover(self, grados):
        us = 500 + grados * 1900 // 180
        self.servo.duty_u16(int(us * 65535 // 20000))

    def programar(self, retardo_ms, duracion_ms):
        """El brazo se cerrará dentro de retardo_ms y se quedará cerrado duracion_ms."""
        ahora = time.ticks_ms()
        cerrar_en = time.ticks_add(ahora, retardo_ms)
        abrir_en = time.ticks_add(cerrar_en, duracion_ms)
        self.programados.append((cerrar_en, abrir_en))
        print("  Servo {}: se movera en {} ms".format(self.nombre, retardo_ms))

    def cerrada_en(self, momento):
        """True si el brazo estará cruzado en ese momento (para avisar choques)."""
        for cerrar_en, abrir_en in self.programados:
            if time.ticks_diff(momento, cerrar_en) >= 0 and time.ticks_diff(abrir_en, momento) >= 0:
                return True
        return False

    def revisar(self):
        """Mueve el servo según lo programado. True si acaba de terminar de aventar un cubo."""
        ahora = time.ticks_ms()
        termino = False
        # Quitar los movimientos que ya terminaron
        pendientes = []
        for cerrar_en, abrir_en in self.programados:
            if time.ticks_diff(ahora, abrir_en) >= 0:
                termino = True
            else:
                pendientes.append((cerrar_en, abrir_en))
        self.programados = pendientes

        debe_cerrar = self.cerrada_en(ahora)
        if debe_cerrar and not self.esta_cerrada:
            self._mover(self.cerrada)
            self.esta_cerrada = True
            print("  Servo {} -> {} grados (aventando cubo)".format(self.nombre, self.cerrada))
        elif not debe_cerrar and self.esta_cerrada:
            self._mover(self.abierta)
            self.esta_cerrada = False
            print("  Servo {} -> {} grados (regreso)".format(self.nombre, self.abierta))
        return termino and not self.esta_cerrada

    def abrir(self):
        """Cancela todo y regresa a 90° (al apagar o por error)."""
        self.programados = []
        self._mover(self.abierta)
        self.esta_cerrada = False


compuerta = {
    "AZUL": Compuerta("AZUL", PIN_SERVO_AZUL, AZUL_ABIERTA, AZUL_CERRADA),
    "ROJO": Compuerta("ROJO", PIN_SERVO_ROJO, ROJO_ABIERTA, ROJO_CERRADA),
}


def abrir_compuertas():
    for c in compuerta.values():
        c.abrir()


# ---------------------------------------------------------------------
# INTERRUPTOR
# ---------------------------------------------------------------------
def interruptor_fisico():
    """Estado del interruptor físico KCD1 (GPIO23). True = en I."""
    a = interruptor.value()
    time.sleep_ms(5)
    b = interruptor.value()
    if a != b:                     # rebote: volver a leer
        time.sleep_ms(20)
        a = interruptor.value()
    encendido = (a == 0)
    return (not encendido) if INTERRUPTOR_INVERTIDO else encendido


def interruptor_encendido():
    """La banda puede funcionar solo si el interruptor físico Y el botón
    de la página están encendidos."""
    web = consultar_control()
    return interruptor_fisico() and web and not calibrando_web and COLORES is not None


def motivo_apagado():
    """(línea 1, línea 2, estado para la página) según por qué no funciona la banda."""
    if calibrando_web:
        return "CALIBRACION WEB", "COLOCA EL CUBO", "CALIBRANDO"
    if COLORES is None:
        return "SIN CALIBRAR", "CALIBRA EN WEB", "SIN CALIBRAR"
    if not interruptor_fisico():
        return "BANDA APAGADA", "INTERRUPTOR EN O", "APAGADA (FISICO)"
    return "BANDA APAGADA", "DESDE LA PAGINA", "APAGADA (PAGINA)"


# ---------------------------------------------------------------------
# SENSOR DE COLOR TCS3200
# ---------------------------------------------------------------------
FILTROS = {"R": (0, 0), "G": (1, 1), "B": (0, 1), "C": (1, 0)}


def frecuencia(canal, muestras=8):
    a, b = FILTROS[canal]
    s2.value(a)
    s3.value(b)
    time.sleep_us(300)
    suma, validas = 0, 0
    for _ in range(muestras):
        t = time_pulse_us(salida_sensor, 1, 25000)
        if t > 0:
            suma += t
            validas += 1
    if validas < muestras // 2:
        return None
    return int(1000000 / (2 * suma / validas))


def leer_sensor():
    """(R, G, B, Claro) en Hz, o None si la lectura falló."""
    valores = []
    for canal in ("R", "G", "B", "C"):
        f = frecuencia(canal)
        if f is None:
            return None
        valores.append(f)
    return tuple(valores)


def promedio_sensor(n=12):
    acum, ok = [0, 0, 0, 0], 0
    for _ in range(n * 2):
        v = leer_sensor()
        if v:
            for i in range(4):
                acum[i] += v[i]
            ok += 1
            if ok == n:
                break
        time.sleep_ms(20)
    if ok < n // 2:
        return None
    return tuple(int(x / ok) for x in acum)


def proporcion(v):
    total = v[0] + v[1] + v[2]
    return (v[0] / total, v[1] / total, v[2] / total) if total else (0, 0, 0)


def clasificar(lectura, claro_banda):
    """None = no hay cubo; 'ROJO' / 'AZUL' / 'VERDE'; o 'DESCONOCIDO'."""
    if lectura[3] < claro_banda * (1 + UMBRAL_OBJETO):
        return None
    p = proporcion(lectura)
    mejor, menor = None, 9.0
    for color, ref in COLORES.items():
        r = proporcion(ref)
        d = ((p[0] - r[0]) ** 2 + (p[1] - r[1]) ** 2 + (p[2] - r[2]) ** 2) ** 0.5
        if d < menor:
            mejor, menor = color, d
    return mejor if menor <= DISTANCIA_MAXIMA else "DESCONOCIDO"


# ---------------------------------------------------------------------
# CALIBRACIONES
# ---------------------------------------------------------------------
# ---------------------------------------------------------------------
# CALIBRACIÓN DESDE LA PÁGINA (http://IP:5000/calibracion)
# ---------------------------------------------------------------------
def cargar_calibracion():
    """Al encender: lee la calibración guardada en la memoria del ESP32."""
    global COLORES, version_calibracion
    try:
        with open(ARCHIVO_CALIBRACION) as f:
            datos = json.load(f)
        COLORES = {c: tuple(v) for c, v in datos["colores"].items()}
        version_calibracion = datos.get("version", 0)
        print("Calibracion cargada de la memoria (version {})".format(version_calibracion))
    except (OSError, ValueError, KeyError):
        print("Sin calibracion guardada: calibra en la pagina /calibracion")


def descargar_calibracion():
    """Trae de la página la calibración nueva y la guarda en la memoria del ESP32."""
    global COLORES, version_calibracion
    r = None
    try:
        try:
            r = requests.get(SERVIDOR + "/api/calibracion/actual", timeout=2)
        except TypeError:
            r = requests.get(SERVIDOR + "/api/calibracion/actual")
        if r.status_code != 200:
            return
        datos = r.json()
        colores = datos.get("colores")
        if not colores:
            return
        COLORES = {c: tuple(v) for c, v in colores.items()}
        version_calibracion = datos.get("version", 0)
        with open(ARCHIVO_CALIBRACION, "w") as f:
            json.dump({"colores": colores, "version": version_calibracion}, f)
        print("CALIBRACION NUEVA aplicada y guardada (version {}): {}".format(version_calibracion, COLORES))
        pantalla.mostrar("CALIBRACION", "GUARDADA OK")
        time.sleep_ms(1200)
    except Exception as e:
        print("No se pudo descargar la calibracion:", e)
    finally:
        if r:
            r.close()


def atender_comando():
    """Si la página pidió medir un cubo, lo mide y manda el resultado."""
    global comando_pendiente, ultimo_comando_id
    if not comando_pendiente:
        return False
    cmd = comando_pendiente
    comando_pendiente = None
    ultimo_comando_id = cmd.get("id")
    color = cmd.get("color", "?")
    print("CALIBRACION: midiendo cubo", color)
    pantalla.mostrar("MIDIENDO " + color, "NO MUEVAS CUBO")
    v = promedio_sensor(20)
    if v is None:
        print("  ERROR DE SENSOR al medir")
        _post("/api/calibracion/medida", {"id": cmd.get("id"), "color": color, "error": "ERROR DE SENSOR"})
        pantalla.mostrar("ERROR DE SENSOR", "REVISAR CONEXION")
    else:
        print("  {} -> R={} G={} B={} Claro={}".format(color, v[0], v[1], v[2], v[3]))
        _post("/api/calibracion/medida", {"id": cmd.get("id"), "color": color, "valores": list(v)})
        pantalla.mostrar(color + " MEDIDO", "C={}".format(v[3]))
    time.sleep_ms(1200)
    return True


def calibrar_banda():
    """Al encender: mide la banda vacía (detenida) como referencia."""
    pantalla.mostrar("CALIBRANDO", "BANDA VACIA")
    print("SISTEMA INICIADO: calibrando banda (sin cubos sobre la banda)...")
    time.sleep(1)
    v = promedio_sensor(15)
    if v is None:
        return None
    print("  Banda vacia -> Claro = {} Hz".format(v[3]))
    minimo = min(c[3] for c in COLORES.values())
    if minimo < v[3] * (1 + UMBRAL_OBJETO):
        print("  AVISO: algun cubo casi no se distingue de la banda.")
        print("  Acerca el sensor a los cubos o baja UMBRAL_OBJETO.")
    return v[3]


# ---------------------------------------------------------------------
# CICLO DE UN CUBO: servo primero -> banda avanza -> se detiene
# ---------------------------------------------------------------------
def clasificar_cubo(color):
    """1) Cruza el servo de ese color (VERDE: ninguno).
    2) Enciende la banda a VELOCIDAD durante TIEMPO_AVANCE_MS.
    3) Detiene la banda y regresa el servo a 90°.
    Devuelve False si se apagó el interruptor a la mitad."""
    if color in compuerta:
        c = compuerta[color]
        c._mover(c.cerrada)
        c.esta_cerrada = True
        pantalla.mostrar("COLOR: " + color, "MOVIENDO SERVO")
        print("  1) Servo {} -> {} grados (moviendose, banda DETENIDA)".format(color, c.cerrada))
        time.sleep_ms(ESPERA_SERVO_MS)        # espera a que termine de girar
        print("  2) Servo {} en posicion".format(color))
    else:
        pantalla.mostrar("COLOR: VERDE", "SIGUE DE FRENTE")
        print("  VERDE: ningun servo se mueve, sigue de frente")
        time.sleep_ms(800)

    pantalla.mostrar("BANDA AVANZANDO", "COLOR: " + color)
    motor_avanzar()
    duracion = TIEMPO_AVANCE_MS[color]
    print("  3) Banda avanzando al {} % durante {:.0f} s".format(VELOCIDAD, duracion / 1000))
    inicio = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), inicio) < duracion:
        if not interruptor_encendido():
            motor_detener()
            abrir_compuertas()
            return False
        time.sleep_ms(10)

    motor_detener()
    time.sleep_ms(200)
    abrir_compuertas()                        # el servo regresa a 90°
    print("  4) Banda detenida, servo de regreso a 90 grados")
    global ultimo_color, momento_color
    contador[color] += 1
    ultimo_color, momento_color = color, time.ticks_ms()
    pantalla.mostrar("CLASIFICACION", "REALIZADA")
    print("CLASIFICACION REALIZADA: {}  ->  {}".format(color, conteo()))
    time.sleep_ms(1200)

    # Guardar en la página / Google Sheets (la banda ya está detenida)
    pendientes.append({"color": color, "cantidad": contador[color], "t": time.ticks_ms()})
    if USAR_WIFI:
        pantalla.mostrar("GUARDANDO DATOS", conteo())
        if not wlan.isconnected():
            conectar_wifi(3000)
        if enviar_pendientes():
            pantalla.mostrar("GUARDADO EN WEB", conteo())
        else:
            pantalla.mostrar("SIN CONEXION WEB", "{} PENDIENTE(S)".format(len(pendientes)))
            print("  No se pudo enviar; se reintentara (pendientes: {})".format(len(pendientes)))
        time.sleep_ms(1200)
    return True


# ---------------------------------------------------------------------
# PROGRAMA PRINCIPAL
# ---------------------------------------------------------------------
def principal():
    motor_detener()
    abrir_compuertas()

    pantalla.mostrar("SISTEMA INICIADO", "BANDA INTELIG.")
    print("SISTEMA INICIADO")
    time.sleep(1)

    if USAR_WIFI:
        pantalla.mostrar("CONECTANDO WIFI", WIFI_SSID)
        if conectar_wifi():
            ip = wlan.ifconfig()[0]
            print("WiFi conectado. IP del ESP32:", ip)
            pantalla.mostrar("WIFI CONECTADO", ip)
            latido("INICIADO", forzar=True)
        else:
            print("Sin WiFi: la banda funciona igual; se reintentara despues")
            pantalla.mostrar("SIN WIFI", "SE REINTENTARA")
        time.sleep(1.5)

    cargar_calibracion()

    while True:
        # --- Esperar a que se encienda el interruptor ---
        if not interruptor_encendido():
            motor_detener()
            abrir_compuertas()
            print("BANDA DETENIDA  (necesita: calibracion, interruptor fisico en I y boton de la pagina encendido)")
            anterior = None
            while not interruptor_encendido():
                if atender_comando():           # medición pedida desde /calibracion
                    anterior = None
                linea1, linea2, estado = motivo_apagado()
                if (linea1, linea2) != anterior:  # avisa cuando cambia el motivo
                    print("{}: {}".format(linea1, linea2))
                    pantalla.mostrar(linea1, linea2)
                    latido(estado, forzar=True)
                    anterior = (linea1, linea2)
                latido(estado)
                time.sleep_ms(100)

        # --- Calibración de la banda vacía (detenida) ---
        claro_banda = calibrar_banda()
        if claro_banda is None:
            print("ERROR DE SENSOR al calibrar. Reintentando en 2 s...")
            pantalla.mostrar("ERROR DE SENSOR", "REVISAR CONEXION")
            time.sleep(2)
            continue
        print("SISTEMA LISTO: banda detenida, DETECTANDO COLOR (coloca un cubo bajo el sensor)")
        pantalla.mostrar("BANDA DETENIDA", "ESPERANDO COLOR")
        latido("ESPERANDO COLOR", forzar=True)

        candidato, repeticiones, errores = None, 0, 0

        while interruptor_encendido():
            # 1) Leer el sensor (la banda está detenida)
            lectura = leer_sensor()
            if lectura is None:
                errores += 1
                if errores == ERRORES_PARA_ALARMA:
                    print("ERROR DE SENSOR: revisa la conexion (OUT->D35, VCC, GND, LED)")
                    pantalla.mostrar("ERROR DE SENSOR", "REVISAR CONEXION")
                time.sleep_ms(200)
                continue
            if errores >= ERRORES_PARA_ALARMA:
                print("Sensor recuperado. DETECTANDO COLOR")
                pantalla.mostrar("BANDA DETENIDA", "ESPERANDO COLOR")
            errores = 0

            color = clasificar(lectura, claro_banda)
            if color is None:                 # no hay cubo
                candidato, repeticiones = None, 0
                pantalla.mostrar("BANDA DETENIDA", "ESPERANDO COLOR")
                latido("ESPERANDO COLOR")      # cada 10 s avisa a la página
                time.sleep_ms(50)
                continue
            pantalla.mostrar("DETECTANDO COLOR", "...")

            # 2) Confirmar el color con varias lecturas iguales
            if color == candidato:
                repeticiones += 1
            else:
                candidato, repeticiones = color, 1
            if repeticiones < LECTURAS_IGUALES:
                continue

            # 3) Color confirmado
            if color == "DESCONOCIDO":
                print("COLOR NO RECONOCIDO {} -> retira el cubo".format(lectura))
                pantalla.mostrar("COLOR NO", "RECONOCIDO")
            else:
                print("COLOR: {}   R={} G={} B={} Claro={}".format(color, *lectura))
                if not clasificar_cubo(color):
                    break                     # se apagó el interruptor

            # 4) No volver a clasificar el mismo cubo: esperar sensor vacío
            avisado = False
            while interruptor_encendido():
                v = leer_sensor()
                if v and clasificar(v, claro_banda) is None:
                    break
                if not avisado:
                    print("El cubo sigue bajo el sensor: retiralo")
                    pantalla.mostrar("RETIRA EL CUBO", "DEL SENSOR")
                    avisado = True
                time.sleep_ms(200)
            candidato, repeticiones = None, 0
            print("DETECTANDO COLOR (banda detenida)")
            pantalla.mostrar("BANDA DETENIDA", "ESPERANDO COLOR")

        # Interruptor físico en O o botón de la página apagado
        motor_detener()
        abrir_compuertas()
        linea1, linea2, estado = motivo_apagado()
        pantalla.mostrar(linea1, linea2)
        latido(estado, forzar=True)


# Al guardarlo en el ESP32 como main.py, este programa arranca solo al
# conectar el ESP32 (sin Thonny). Si ocurre un error inesperado, el ESP32
# se reinicia solo para que la banda vuelva a funcionar.
try:
    principal()
except KeyboardInterrupt:
    print("Detenido desde Thonny")
    motor_detener()
    abrir_compuertas()
    pantalla.mostrar("BANDA APAGADA", conteo())
except Exception as e:
    motor_detener()
    abrir_compuertas()
    print("ERROR inesperado:", e)
    pantalla.mostrar("ERROR: REINICIO", str(e)[:16])
    time.sleep(3)
    import machine
    machine.reset()
