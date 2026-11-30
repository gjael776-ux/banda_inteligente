# prueba_motor.py — Verifica el motor TT con el L298N y mide la velocidad de la banda
# Requiere: config.py y hardware.py guardados en el ESP32. Ejecutar con F5 en Thonny.
# IMPORTANTE: el jumper ENA del L298N debe estar QUITADO (ENA va al GPIO).

import time
import config
from hardware import Motor

motor = Motor()

print("1) Prueba de arranque por pasos")
print("2) Medir velocidad (10 s a VELOCIDAD_BANDA)")
opcion = input("Opcion: ").strip()

try:
    if opcion == "2":
        print("Marca un punto en la banda con cinta. Inicia en 3 s...")
        time.sleep(3)
        motor.avanzar()
        time.sleep(10)
        motor.detener()
        print("Mide cuantos mm avanzo la marca y dividelo entre 10 = mm/s.")
        print("Luego: TIEMPO_A_COMPUERTA = distancia_sensor_compuerta_mm / mm_s * 1000")
    else:
        for pct in (40, 55, 70, config.VELOCIDAD_MAXIMA):
            print("Avanzando al {} %".format(pct))
            motor.avanzar(pct)
            time.sleep(3)
        motor.detener()
        print("Detenido. Si la banda giro al reves, pon SENTIDO_INVERTIDO = True en config.py")
        print("Si a 40 % no arranca, sube VELOCIDAD_BANDA; elige la menor que mueva bien los cubos.")
finally:
    motor.detener()
