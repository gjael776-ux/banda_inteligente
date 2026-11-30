# calibrar_sensor.py — Prueba y calibración del TCS3200 (GY-31)
# Requiere: config.py y hardware.py en el ESP32. Ejecutar con F5 en Thonny.
# La banda debe estar DETENIDA. El sensor queda fijo en su soporte, a la
# misma altura a la que pasarán los cubos.
#
# 1) Lee la banda vacía y cada cubo (rojo, azul, verde) quieto bajo el sensor.
# 2) Imprime el bloque CALIBRACION = {...} para pegarlo en config.py.
# 3) Entra en modo verificación: muestra en vivo qué color reconoce.

import time
import config
from hardware import SensorColor, clasificar, cromaticidad

sensor = SensorColor()

print("Lectura de prueba (sensor al aire):", sensor.leer())
if sensor.leer() is None:
    print("ERROR: no llegan pulsos por OUT (GPIO{}).".format(config.PIN_OUT))
    print("Revisa VCC=3V3, GND, OE a GND y el cable OUT.")
    raise SystemExit

muestras = {}
for nombre, instruccion in (
    ("BANDA", "Deja la BANDA VACIA bajo el sensor"),
    ("ROJO", "Coloca el cubo ROJO bajo el sensor"),
    ("AZUL", "Coloca el cubo AZUL bajo el sensor"),
    ("VERDE", "Coloca el cubo VERDE bajo el sensor"),
):
    input(instruccion + " y presiona Enter...")
    v = sensor.promedio(15)
    if v is None:
        print("Fallaron demasiadas lecturas. Revisa el cableado y vuelve a ejecutar.")
        raise SystemExit
    muestras[nombre] = v
    c = cromaticidad(v)
    print("  {}: R={} G={} B={} Claro={}  (proporcion r={:.2f} g={:.2f} b={:.2f})"
          .format(nombre, v[0], v[1], v[2], v[3], c[0], c[1], c[2]))

# Revisión rápida de que la calibración sirve
claro_banda = muestras["BANDA"][3]
minimo_cubos = min(muestras[c][3] for c in ("ROJO", "AZUL", "VERDE"))
subida = minimo_cubos / claro_banda - 1 if claro_banda else 0
print("\nEl cubo mas oscuro sube {:.0f} % sobre la banda en el canal Claro.".format(subida * 100))
if subida < config.UMBRAL_OBJETO * 1.3:
    print("AVISO: poca diferencia con la banda. Acerca el sensor o baja UMBRAL_OBJETO a {:.2f}"
          .format(max(0.10, subida * 0.6)))

print("\n========== COPIA ESTO EN config.py ==========")
print("CALIBRACION = {")
for nombre in ("BANDA", "ROJO", "AZUL", "VERDE"):
    print('    "{}": {},'.format(nombre, muestras[nombre]))
print("}")
print("=============================================\n")

print("Modo verificacion: pon cubos bajo el sensor (Ctrl+C para salir)")
while True:
    v = sensor.leer()
    if v is None:
        print("ERROR DE LECTURA")
    else:
        print("R={:6d} G={:6d} B={:6d} C={:6d} -> {}".format(v[0], v[1], v[2], v[3],
              clasificar(v, muestras) or "sin objeto"))
    time.sleep_ms(400)
