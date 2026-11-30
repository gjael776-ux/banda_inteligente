# prueba_lcd.py — Verifica la pantalla LCD 16x2 I2C
# Antes: guarda config.py, hardware.py y lcd_i2c.py en el ESP32.
# Luego abre este archivo en Thonny y presiona F5 (no hace falta guardarlo en el ESP32).

import time
from machine import I2C, Pin
import config
from hardware import Pantalla

i2c = I2C(0, scl=Pin(config.PIN_SCL), sda=Pin(config.PIN_SDA), freq=100000)
encontrados = i2c.scan()
print("Dispositivos I2C:", [hex(d) for d in encontrados])
if not encontrados:
    print("No se encontró la LCD. Revisa SDA=GPIO{}, SCL=GPIO{}, VCC=5V y GND."
          .format(config.PIN_SDA, config.PIN_SCL))
else:
    p = Pantalla()
    mensajes = [
        ("SISTEMA INICIADO", "Prueba LCD"),
        ("BANDA ENCENDIDA", "R0 A0 V0"),
        ("DETECTANDO COLOR", ""),
        ("COLOR: ROJO", ""),
        ("COLOR: AZUL", ""),
        ("COLOR: VERDE", ""),
        ("CLASIFICACION", "REALIZADA"),
        ("BANDA APAGADA", ""),
        ("ERROR DE SENSOR", "REVISAR CONEXION"),
    ]
    for l1, l2 in mensajes:
        p.mostrar(l1, l2)
        print("Mostrando:", l1, "|", l2)
        time.sleep(1.5)
    p.mostrar("PRUEBA LCD OK", "Direccion " + hex(p.direccion))
    print("Si no ves texto, gira el potenciometro azul del modulo I2C (contraste).")
