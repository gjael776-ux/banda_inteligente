# =====================================================================
# prueba_sistema.py — PRUEBA DEL SISTEMA (sin pantalla LCD)
# ESP32 DevKit V1 · MicroPython · Thonny
#
# Funciona solo: NO necesita otros archivos en el ESP32.
# Abrir en Thonny y presionar F5. Los mensajes salen en la consola (Shell).
#
# Funcionamiento:
#   1. Interruptor en I -> calibra la banda vacía; la banda queda DETENIDA
#   2. Espera a que el sensor detecte un cubo (rojo, azul o verde)
#   3. Al detectarlo, la banda AVANZA:
#        AZUL  -> al 1 s se activa SOLO el servo AZUL y avienta el cubo
#        ROJO  -> a los 1.5 s se activa SOLO el servo ROJO y avienta el cubo
#        VERDE -> ningún servo se mueve, el cubo sigue hasta el final
#   4. El servo regresa a 90°, la banda se DETIENE y espera el siguiente cubo
#   Interruptor en O -> todo se detiene
# =====================================================================

from machine import Pin, PWM, time_pulse_us
import time

# ---------------------------------------------------------------------
# PINES (los mismos de CONEXIONES.md)
# ---------------------------------------------------------------------
PIN_S0, PIN_S1, PIN_S2, PIN_S3, PIN_OUT = 32, 33, 25, 26, 35
PIN_ENA, PIN_IN1, PIN_IN2 = 27, 16, 17
PIN_SERVO_AZUL, PIN_SERVO_ROJO = 18, 19
PIN_INTERRUPTOR = 23

# ---------------------------------------------------------------------
# AJUSTES
# ---------------------------------------------------------------------
# ---- PRUEBA DE VELOCIDAD: cambia SOLO este número (10, 20, 30, ... máximo 85) ----
VELOCIDAD = 10                 # % de PWM del motor amarillo

# Los tiempos de abajo se midieron a 60 %. El programa los ajusta solo:
# a menor velocidad, el cubo tarda más en llegar y los tiempos crecen.
VELOCIDAD_REFERENCIA = 60

# Impulso de arranque: a velocidades bajas el motor TT no arranca solo.
IMPULSO_ARRANQUE = 60          # % durante un instante al arrancar
TIEMPO_IMPULSO_MS = 150
SENTIDO_INVERTIDO = True       # probado: la banda avanzaba al revés
INTERRUPTOR_INVERTIDO = False  # True si en "I" el programa dice APAGADO

# Ángulos de los servos (probados con ambos_ciclo.py):
# ABIERTA = 90° (brazo paralelo a la banda), CERRADA = 0° (brazo cruzado hacia adentro).
AZUL_ABIERTA, AZUL_CERRADA = 90, 45
ROJO_ABIERTA, ROJO_CERRADA = 90, 45

# RETARDO_MS: cuánto espera el servo desde que el sensor detecta el color
# hasta que el cubo va llegando a su brazo (el ROJO está más lejos -> más tiempo).
#   Si el brazo se mueve ANTES de que llegue el cubo  -> sube el retardo
#   Si el cubo ya pasó cuando el brazo se mueve       -> baja el retardo
RETARDO_MS = {"AZUL": 1000, "ROJO": 1500}

# TIEMPO_CERRADA_MS: cuánto tiempo se queda el brazo cruzado aventando el cubo
# antes de regresar a 90°.
TIEMPO_CERRADA_MS = {"AZUL": 900, "ROJO": 900}

# Después de que el servo regresa, la banda avanza este tiempo extra y se detiene.
MARGEN_DESPUES_MS = 500

# VERDE no usa servo: tiempo que avanza la banda hasta que el cubo cae al final.
TIEMPO_VERDE_MS = 4000

UMBRAL_OBJETO = 0.35           # el canal claro sube 35 % sobre la banda = hay cubo
DISTANCIA_MAXIMA = 0.12        # tolerancia para reconocer un color
LECTURAS_IGUALES = 3           # lecturas iguales seguidas para confirmar el color
ERRORES_PARA_ALARMA = 5        # lecturas fallidas seguidas = ERROR DE SENSOR

# Valores de color de TUS cubos. Déjalo en None la primera vez:
# el programa te guiará para medirlos y te imprimirá la línea para pegar aquí.
COLORES = None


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
# MOTOR
# ---------------------------------------------------------------------
def _pwm(porcentaje):
    ena.duty_u16(int(65535 * max(0, min(porcentaje, 85)) // 100))


def motor_avanzar():
    adelante = not SENTIDO_INVERTIDO
    in1.value(1 if adelante else 0)
    in2.value(0 if adelante else 1)
    if VELOCIDAD < IMPULSO_ARRANQUE:      # empujón corto para que arranque
        _pwm(IMPULSO_ARRANQUE)
        time.sleep_ms(TIEMPO_IMPULSO_MS)
    _pwm(VELOCIDAD)


def escalar(ms):
    """Ajusta un tiempo medido a VELOCIDAD_REFERENCIA a la VELOCIDAD actual."""
    return int(ms * VELOCIDAD_REFERENCIA / max(VELOCIDAD, 1))


def motor_detener():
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
def interruptor_encendido():
    a = interruptor.value()
    time.sleep_ms(5)
    b = interruptor.value()
    if a != b:                     # rebote: volver a leer
        time.sleep_ms(20)
        a = interruptor.value()
    encendido = (a == 0)
    return (not encendido) if INTERRUPTOR_INVERTIDO else encendido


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
def calibrar_colores():
    """Solo la primera vez: mide tus cubos con ayuda de la consola."""
    global COLORES
    print("\n=== CALIBRACION DE COLORES (solo la primera vez) ===")
    print("Banda DETENIDA. Coloca cada cubo QUIETO bajo el sensor.")
    medidos = {}
    for color in ("ROJO", "AZUL", "VERDE"):
        input("Coloca el cubo {} y presiona Enter...".format(color))
        v = promedio_sensor()
        if v is None:
            print("ERROR DE SENSOR: no llegan lecturas. Revisa OUT->D35, VCC y GND.")
            raise SystemExit
        medidos[color] = v
        print("  {} -> R={} G={} B={} Claro={}".format(color, v[0], v[1], v[2], v[3]))
    COLORES = medidos
    input("Retira el cubo (banda vacia bajo el sensor) y presiona Enter...")
    print("\nPara no repetir este paso, pega esta linea en lugar de COLORES = None:")
    print("COLORES = {}".format(medidos))
    print("====================================================\n")


def calibrar_banda():
    """Al encender: mide la banda vacía (detenida) como referencia."""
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
# CICLO DE UN CUBO: avanzar, aventar con el servo y detener
# ---------------------------------------------------------------------
def tiempo_de_banda(color):
    """Cuánto tiempo avanza la banda para ese color."""
    if color in RETARDO_MS:
        return escalar(RETARDO_MS[color] + TIEMPO_CERRADA_MS[color] + MARGEN_DESPUES_MS)
    return escalar(TIEMPO_VERDE_MS)


def clasificar_cubo(color):
    """Avanza la banda, mueve SOLO el servo de ese color y se detiene.
    Devuelve False si se apagó el interruptor a la mitad."""
    if color in compuerta:
        compuerta[color].programar(escalar(RETARDO_MS[color]), escalar(TIEMPO_CERRADA_MS[color]))
    else:
        print("  VERDE: ningun servo se mueve, sigue de frente")

    motor_avanzar()
    print("  Banda avanzando al {} % durante {:.1f} s".format(VELOCIDAD, tiempo_de_banda(color) / 1000))
    inicio = time.ticks_ms()
    duracion = tiempo_de_banda(color)
    while time.ticks_diff(time.ticks_ms(), inicio) < duracion:
        for c in compuerta.values():
            c.revisar()                       # mueve el servo en su momento
        if not interruptor_encendido():
            motor_detener()
            abrir_compuertas()
            return False
        time.sleep_ms(10)

    motor_detener()
    abrir_compuertas()                        # por seguridad, ambos a 90°
    contador[color] += 1
    print("CLASIFICACION REALIZADA: {}  ->  R:{} A:{} V:{}".format(
        color, contador["ROJO"], contador["AZUL"], contador["VERDE"]))
    return True


# ---------------------------------------------------------------------
# PROGRAMA PRINCIPAL
# ---------------------------------------------------------------------
def principal():
    motor_detener()
    abrir_compuertas()

    if COLORES is None:
        calibrar_colores()

    while True:
        # --- Esperar a que se encienda el interruptor ---
        if not interruptor_encendido():
            print("BANDA APAGADA  (pon el interruptor en I para iniciar)")
            while not interruptor_encendido():
                time.sleep_ms(100)

        # --- Calibración de la banda vacía (detenida) ---
        claro_banda = calibrar_banda()
        if claro_banda is None:
            print("ERROR DE SENSOR al calibrar. Reintentando en 2 s...")
            time.sleep(2)
            continue
        print("SISTEMA LISTO: banda detenida, DETECTANDO COLOR (coloca un cubo bajo el sensor)")

        candidato, repeticiones, errores = None, 0, 0

        while interruptor_encendido():
            # 1) Leer el sensor (la banda está detenida)
            lectura = leer_sensor()
            if lectura is None:
                errores += 1
                if errores == ERRORES_PARA_ALARMA:
                    print("ERROR DE SENSOR: revisa la conexion (OUT->D35, VCC, GND, LED)")
                time.sleep_ms(200)
                continue
            if errores >= ERRORES_PARA_ALARMA:
                print("Sensor recuperado. DETECTANDO COLOR")
            errores = 0

            color = clasificar(lectura, claro_banda)
            if color is None:                 # no hay cubo
                candidato, repeticiones = None, 0
                time.sleep_ms(50)
                continue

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
                    avisado = True
                time.sleep_ms(200)
            candidato, repeticiones = None, 0
            print("DETECTANDO COLOR (banda detenida)")

        # Interruptor en O
        motor_detener()
        abrir_compuertas()


try:
    principal()
except KeyboardInterrupt:
    print("Detenido desde Thonny")
finally:
    motor_detener()
    abrir_compuertas()
