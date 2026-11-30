# prueba_interruptor.py — Verifica el interruptor KCD1 (GPIO23 a GND)
# Requiere: config.py y hardware.py en el ESP32. Ejecutar con F5; Ctrl+C para salir.

import time
import config
from hardware import Interruptor

sw = Interruptor()
anterior = None
print("Cambia el interruptor de posicion (GPIO{})...".format(config.PIN_INTERRUPTOR))
while True:
    estado = sw.encendido()
    if estado != anterior:
        print("Interruptor:", "ENCENDIDO (banda en marcha)" if estado else "APAGADO (banda detenida)")
        anterior = estado
    time.sleep_ms(20)
