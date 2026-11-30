# =====================================================================
# hardware.py — Clases para cada componente de la banda
# (las usan main.py y los programas de prueba)
# =====================================================================

import time
from machine import Pin, PWM, I2C, time_pulse_us

import config


# ---------------------------------------------------------------------
# MOTOR TT con puente H L298N (canal A)
# ---------------------------------------------------------------------
class Motor:
    def __init__(self):
        self.ena = PWM(Pin(config.PIN_ENA), freq=1000, duty_u16=0)
        self.in1 = Pin(config.PIN_IN1, Pin.OUT, value=0)
        self.in2 = Pin(config.PIN_IN2, Pin.OUT, value=0)
        self.velocidad = 0

    def avanzar(self, porcentaje=None):
        if porcentaje is None:
            porcentaje = config.VELOCIDAD_BANDA
        porcentaje = max(0, min(config.VELOCIDAD_MAXIMA, porcentaje))
        adelante = not config.SENTIDO_INVERTIDO
        self.in1.value(1 if adelante else 0)
        self.in2.value(0 if adelante else 1)
        self.ena.duty_u16(int(65535 * porcentaje // 100))
        self.velocidad = porcentaje

    def detener(self):
        self.ena.duty_u16(0)
        self.in1.value(0)
        self.in2.value(0)
        self.velocidad = 0

    def en_marcha(self):
        return self.velocidad > 0


# ---------------------------------------------------------------------
# COMPUERTA (servo SG90 + brazo)
# Se le programan intervalos de cierre; si dos cubos del mismo color
# vienen seguidos, los intervalos se encadenan y no se abre antes de tiempo.
# ---------------------------------------------------------------------
class Compuerta:
    def __init__(self, nombre, pin, angulo_abierta, angulo_cerrada):
        self.nombre = nombre
        self.pwm = PWM(Pin(pin), freq=50)
        self.abierta_ang = angulo_abierta
        self.cerrada_ang = angulo_cerrada
        self.intervalos = []          # [(inicio_ms, fin_ms)]
        self.cerrada = None
        self.abrir()

    def mover(self, grados):
        grados = max(0, min(180, grados))
        us = 500 + grados * 1900 // 180            # SG90: ~500 us (0°) a ~2400 us (180°)
        self.pwm.duty_u16(int(us * 65535 // 20000))

    def abrir(self):
        self.mover(self.abierta_ang)
        self.cerrada = False

    def cerrar(self):
        self.mover(self.cerrada_ang)
        self.cerrada = True

    def programar(self, inicio_ms, fin_ms):
        self.intervalos.append((inicio_ms, fin_ms))

    def estara_cerrada(self, momento_ms):
        for ini, fin in self.intervalos:
            if time.ticks_diff(momento_ms, ini) >= 0 and time.ticks_diff(fin, momento_ms) >= 0:
                return True
        return False

    def cancelar(self):
        self.intervalos = []
        self.abrir()

    def actualizar(self, ahora):
        """Mueve el servo según los intervalos. Devuelve True si se acaba de abrir."""
        self.intervalos = [iv for iv in self.intervalos if time.ticks_diff(iv[1], ahora) >= 0]
        debe_cerrar = self.estara_cerrada(ahora)
        if debe_cerrar and not self.cerrada:
            self.cerrar()
        elif not debe_cerrar and self.cerrada:
            self.abrir()
            return True
        return False


# ---------------------------------------------------------------------
# SENSOR DE COLOR TCS3200 / GY-31
# Salida: onda cuadrada cuya frecuencia es proporcional a la luz.
# S0/S1 = escala de frecuencia (20 %), S2/S3 = filtro (R, G, B, Claro).
# Se mide la duración de varios semiperiodos con time_pulse_us.
# ---------------------------------------------------------------------
_FILTROS = {          # (S2, S3)
    "R": (0, 0),
    "B": (0, 1),
    "C": (1, 0),      # sin filtro (claro)
    "G": (1, 1),
}


class SensorColor:
    MUESTRAS = 8
    ESPERA_US = 25000     # si no hay pulsos en 25 ms se considera falla

    def __init__(self):
        self.s0 = Pin(config.PIN_S0, Pin.OUT)
        self.s1 = Pin(config.PIN_S1, Pin.OUT)
        self.s2 = Pin(config.PIN_S2, Pin.OUT)
        self.s3 = Pin(config.PIN_S3, Pin.OUT)
        self.out = Pin(config.PIN_OUT, Pin.IN)
        # Escala 20 %: S0 = 1, S1 = 0  (recomendada para microcontroladores)
        self.s0.value(1)
        self.s1.value(0)

    def _frecuencia(self, canal):
        s2, s3 = _FILTROS[canal]
        self.s2.value(s2)
        self.s3.value(s3)
        time.sleep_us(300)                         # deja estabilizar el filtro
        suma = 0
        validas = 0
        for _ in range(self.MUESTRAS):
            t = time_pulse_us(self.out, 1, self.ESPERA_US)
            if t > 0:
                suma += t
                validas += 1
        if validas < self.MUESTRAS // 2:
            return None                            # lectura fallida
        return int(1000000 / (2 * suma / validas))   # Hz

    def leer(self):
        """Devuelve (R, G, B, Claro) en Hz, o None si hubo error de lectura."""
        valores = []
        for canal in ("R", "G", "B", "C"):
            f = self._frecuencia(canal)
            if f is None:
                return None
            valores.append(f)
        return tuple(valores)

    def promedio(self, n=15):
        """Promedia n lecturas válidas (para calibrar). None si fallan demasiadas."""
        acum = [0, 0, 0, 0]
        ok = 0
        for _ in range(n * 2):
            v = self.leer()
            if v:
                for i in range(4):
                    acum[i] += v[i]
                ok += 1
                if ok == n:
                    break
        if ok < n // 2:
            return None
        return tuple(int(a / ok) for a in acum)


def cromaticidad(rgbc):
    """Proporción de cada color (independiente del brillo)."""
    r, g, b = rgbc[0], rgbc[1], rgbc[2]
    total = r + g + b
    if total <= 0:
        return (0, 0, 0)
    return (r / total, g / total, b / total)


def clasificar(lectura, calibracion):
    """
    Devuelve: None (no hay objeto), 'ROJO', 'AZUL', 'VERDE' o 'DESCONOCIDO'.
    Compara la proporción RGB de la lectura con la de cada color calibrado.
    """
    banda_claro = calibracion["BANDA"][3]
    if lectura[3] < banda_claro * (1 + config.UMBRAL_OBJETO):
        return None
    c = cromaticidad(lectura)
    mejor, menor = None, 9.0
    for color in ("ROJO", "AZUL", "VERDE"):
        ref = cromaticidad(calibracion[color])
        d = ((c[0] - ref[0]) ** 2 + (c[1] - ref[1]) ** 2 + (c[2] - ref[2]) ** 2) ** 0.5
        if d < menor:
            mejor, menor = color, d
    return mejor if menor <= config.DISTANCIA_MAXIMA else "DESCONOCIDO"


# ---------------------------------------------------------------------
# PANTALLA LCD 16x2 (PCF8574)
# ---------------------------------------------------------------------
class Pantalla:
    def __init__(self):
        self.lcd = None
        self.lineas = [None, None]
        try:
            from lcd_i2c import LCD
            i2c = I2C(0, scl=Pin(config.PIN_SCL), sda=Pin(config.PIN_SDA), freq=100000)
            dir_ = config.LCD_DIRECCION
            if dir_ is None:
                encontrados = i2c.scan()
                if not encontrados:
                    raise OSError("no se encontró ningún dispositivo I2C")
                dir_ = encontrados[0]
            self.lcd = LCD(i2c, direccion=dir_)
            self.direccion = dir_
        except Exception as e:
            print("LCD no disponible:", e)

    def mostrar(self, linea1, linea2=None):
        for fila, texto in ((0, linea1), (1, linea2)):
            if texto is None:
                continue
            texto = _sin_acentos(texto)[:16]
            if texto != self.lineas[fila]:
                self.lineas[fila] = texto
                if self.lcd:
                    try:
                        self.lcd.linea(fila, texto)
                    except Exception as e:
                        print("Error LCD:", e)
                else:
                    print("[LCD {}] {}".format(fila + 1, texto))


def _sin_acentos(t):
    # El HD44780 no tiene acentos ni Ñ en su juego de caracteres
    for a, b in (("Á", "A"), ("É", "E"), ("Í", "I"), ("Ó", "O"), ("Ú", "U"), ("Ñ", "N"),
                 ("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n")):
        t = t.replace(a, b)
    return t


# ---------------------------------------------------------------------
# INTERRUPTOR KCD1 (con antirrebote)
# ---------------------------------------------------------------------
class Interruptor:
    ANTIRREBOTE_MS = 60

    def __init__(self):
        self.pin = Pin(config.PIN_INTERRUPTOR, Pin.IN, Pin.PULL_UP)
        self.estable = self.pin.value()
        self.ultimo = self.estable
        self.cambio_ms = time.ticks_ms()

    def encendido(self):
        v = self.pin.value()
        ahora = time.ticks_ms()
        if v != self.ultimo:
            self.ultimo = v
            self.cambio_ms = ahora
        elif v != self.estable and time.ticks_diff(ahora, self.cambio_ms) >= self.ANTIRREBOTE_MS:
            self.estable = v
        return self.estable == 0      # cerrado a GND = encendido
