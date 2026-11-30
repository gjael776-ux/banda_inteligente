# lcd_i2c.py — Controlador mínimo para LCD 16x2 con módulo I2C (PCF8574)
# Guardar en el ESP32 con este mismo nombre (Thonny: Archivo > Guardar como > Dispositivo MicroPython)

import time

# Bits del PCF8574 -> pines del LCD
_RS = 0x01
_EN = 0x04
_LUZ = 0x08


class LCD:
    def __init__(self, i2c, direccion=0x27, columnas=16, filas=2):
        self.i2c = i2c
        self.dir = direccion
        self.columnas = columnas
        self.filas = filas
        self.luz = _LUZ
        time.sleep_ms(50)
        # Secuencia de inicio en modo 4 bits
        for _ in range(3):
            self._nibble(0x30)
            time.sleep_ms(5)
        self._nibble(0x20)
        time.sleep_ms(1)
        self._comando(0x28)  # 4 bits, 2 líneas, 5x8
        self._comando(0x0C)  # pantalla encendida, sin cursor
        self._comando(0x06)  # avance a la derecha
        self.limpiar()

    def _escribir(self, dato):
        self.i2c.writeto(self.dir, bytes([dato | self.luz]))

    def _nibble(self, dato, rs=0):
        dato = (dato & 0xF0) | rs
        self._escribir(dato | _EN)
        time.sleep_us(1)
        self._escribir(dato)
        time.sleep_us(50)

    def _comando(self, cmd):
        self._nibble(cmd & 0xF0)
        self._nibble((cmd << 4) & 0xF0)

    def _caracter(self, c):
        self._nibble(c & 0xF0, _RS)
        self._nibble((c << 4) & 0xF0, _RS)

    def limpiar(self):
        self._comando(0x01)
        time.sleep_ms(2)

    def posicion(self, col, fila):
        base = (0x00, 0x40, 0x14, 0x54)[fila]
        self._comando(0x80 | (base + col))

    def linea(self, fila, texto):
        """Escribe una línea completa (rellena con espacios para borrar lo anterior)."""
        texto = str(texto)[: self.columnas]
        texto = texto + " " * (self.columnas - len(texto))
        self.posicion(0, fila)
        for ch in texto:
            o = ord(ch)
            self._caracter(o if o < 128 else 0x3F)  # '?' para acentos
