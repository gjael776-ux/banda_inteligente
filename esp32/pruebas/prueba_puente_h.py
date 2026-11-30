# =====================================================================
# prueba_puente_h.py — Verifica que el L298N controle la VELOCIDAD (ENA)
# ESP32 · MicroPython · Thonny (F5). No necesita otros archivos.
#
# Pines: ENA -> D27 (PWM)   IN1 -> D16   IN2 -> D17
# Ver la consola y observar la banda en cada paso.
# =====================================================================

from machine import Pin, PWM
import time

SENTIDO_INVERTIDO = True       # igual que en tu programa de la banda

ena = PWM(Pin(27), freq=1000, duty_u16=0)
in1 = Pin(16, Pin.OUT, value=0)
in2 = Pin(17, Pin.OUT, value=0)


def direccion_adelante():
    adelante = not SENTIDO_INVERTIDO
    in1.value(1 if adelante else 0)
    in2.value(0 if adelante else 1)


def velocidad(porcentaje):
    ena.duty_u16(int(65535 * porcentaje // 100))


def detener():
    ena.duty_u16(0)
    in1.value(0)
    in2.value(0)


try:
    # ---------------- PRUEBA 1: ENA en 0 % ----------------
    print("\nPRUEBA 1: direccion activada pero velocidad (ENA) en 0 %")
    print("  -> La banda NO debe moverse durante 4 s")
    direccion_adelante()
    velocidad(0)
    time.sleep(4)
    detener()
    print("  Si la banda SE MOVIO: el ESP32 NO controla la velocidad.")
    print("  Causas: jumper ENA todavia puesto, o el cable de D27 esta en el")
    print("  pin de +5V del jumper y no en el pin ENA.")
    time.sleep(2)

    # ---------------- PRUEBA 2: escalones de velocidad ----------------
    print("\nPRUEBA 2: la banda debe ir cada vez MAS RAPIDO")
    for p in (10, 20, 30, 40, 50, 60, 70, 80):
        print("  Velocidad {} % ...".format(p))
        direccion_adelante()
        velocidad(p)
        time.sleep(4)
    detener()

    print("\nRESULTADO:")
    print("  OK  -> En la prueba 1 no se movio y en la prueba 2 fue acelerando.")
    print("         (Es normal que a 10-20 % no se mueva o apenas zumbe.)")
    print("  MAL -> Siempre va a la misma velocidad rapida: revisa el jumper ENA.")
    print("  MAL -> Nunca se mueve: revisa el cable D27 -> ENA, GND comun y bateria.")
finally:
    detener()
    print("Motor detenido")
