# prueba_servos.py — Prueba cada servo por separado y encuentra sus ángulos
# Requiere: config.py y hardware.py en el ESP32. Ejecutar con F5 en Thonny.
# Escribe un ángulo (0-180) y Enter para mover el servo; "s" para salir.
# Anota el ángulo ABIERTA (brazo paralelo a la banda) y CERRADA (brazo cruzado
# en diagonal, tocando el borde opuesto) y ponlos en config.py.

import time
import config
from hardware import Compuerta

print("Servo a probar:  1 = compuerta AZUL (GPIO{})   2 = compuerta ROJA (GPIO{})"
      .format(config.PIN_SERVO_AZUL, config.PIN_SERVO_ROJO))
sel = input("Servo: ").strip()

if sel == "2":
    c = Compuerta("ROJO", config.PIN_SERVO_ROJO, config.SERVO_ROJO_ABIERTA, config.SERVO_ROJO_CERRADA)
else:
    c = Compuerta("AZUL", config.PIN_SERVO_AZUL, config.SERVO_AZUL_ABIERTA, config.SERVO_AZUL_CERRADA)

print("Compuerta", c.nombre, "-> posicion ABIERTA actual:", c.abierta_ang)
print("Comandos: numero = mover | a = abrir | c = cerrar | t = probar 3 ciclos | s = salir")

while True:
    cmd = input("> ").strip().lower()
    if cmd == "s":
        c.abrir()
        break
    elif cmd == "a":
        c.abrir()
    elif cmd == "c":
        c.cerrar()
    elif cmd == "t":
        for _ in range(3):
            c.cerrar(); time.sleep(1)
            c.abrir(); time.sleep(1)
    else:
        try:
            ang = int(cmd)
            c.mover(ang)
            print("Servo en", ang, "grados")
        except ValueError:
            print("Comando no valido")
print("Fin. Anota los angulos en config.py")
