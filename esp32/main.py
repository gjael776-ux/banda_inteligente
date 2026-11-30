# =====================================================================
# main.py — Banda transportadora clasificadora por color
# ESP32 DevKit V1 · MicroPython · Thonny
#
# Lógica mecánica (2 servos, 3 colores):
#   AZUL  -> compuerta 1 (la más cercana al sensor) lo desvía al canal 1
#   ROJO  -> compuerta 2 (la más lejana) lo desvía al canal 2
#   VERDE -> ninguna compuerta se mueve; sigue y cae al final de la banda
#
# Archivos que deben estar guardados en el ESP32:
#   main.py, config.py, hardware.py, lcd_i2c.py  (y red.py si USAR_WIFI = True)
# Todos los pines y ajustes están en config.py.
# =====================================================================

import time
import config
from hardware import Motor, Compuerta, SensorColor, Pantalla, Interruptor, clasificar

# ---------------------------------------------------------------------
# Inicialización
# ---------------------------------------------------------------------
motor = Motor()
motor.detener()                      # la banda nunca arranca sola al energizar

compuerta_azul = Compuerta("AZUL", config.PIN_SERVO_AZUL,
                           config.SERVO_AZUL_ABIERTA, config.SERVO_AZUL_CERRADA)
compuerta_rojo = Compuerta("ROJO", config.PIN_SERVO_ROJO,
                           config.SERVO_ROJO_ABIERTA, config.SERVO_ROJO_CERRADA)
COMPUERTA = {"AZUL": compuerta_azul, "ROJO": compuerta_rojo}
TIEMPO = {"AZUL": config.TIEMPO_A_COMPUERTA_AZUL_MS, "ROJO": config.TIEMPO_A_COMPUERTA_ROJO_MS}

sensor = SensorColor()
pantalla = Pantalla()
interruptor = Interruptor()

red = None
if config.USAR_WIFI:
    from red import Red
    red = Red()

contador = {"ROJO": 0, "AZUL": 0, "VERDE": 0}
finales_pendientes = []     # momentos (ms) en que cada cubo termina su clasificación
mensaje_hasta = 0           # mientras ticks < mensaje_hasta no se cambia el mensaje temporal
ultimo_color = None
momento_color = None


# ---------------------------------------------------------------------
# Funciones auxiliares
# ---------------------------------------------------------------------
def linea_conteo():
    return "R{} A{} V{}".format(contador["ROJO"], contador["AZUL"], contador["VERDE"])


def mostrar_temporal(l1, l2, ms):
    global mensaje_hasta
    pantalla.mostrar(l1, l2)
    mensaje_hasta = time.ticks_add(time.ticks_ms(), ms)


def hay_mensaje_temporal():
    return time.ticks_diff(mensaje_hasta, time.ticks_ms()) > 0


def detener_todo():
    """Detiene el motor y abre las compuertas (cancela lo programado)."""
    motor.detener()
    compuerta_azul.cancelar()
    compuerta_rojo.cancelar()
    finales_pendientes.clear()


def programar_clasificacion(color):
    """Programa la compuerta del color y revisa si dos cubos van demasiado juntos."""
    ahora = time.ticks_ms()
    llegada_azul = time.ticks_add(ahora, TIEMPO["AZUL"])
    llegada_rojo = time.ticks_add(ahora, TIEMPO["ROJO"])

    # Un cubo que NO debe desviarse pasaría por una compuerta cerrada
    choque = False
    if color != "AZUL" and compuerta_azul.estara_cerrada(llegada_azul):
        choque = True
    if color == "VERDE" and compuerta_rojo.estara_cerrada(llegada_rojo):
        choque = True
    if choque:
        print("AVISO: cubos demasiado juntos, el", color, "puede desviarse mal")

    if color in COMPUERTA:
        llegada = TIEMPO[color]
        inicio = time.ticks_add(ahora, max(0, llegada - config.ANTICIPO_CIERRE_MS))
        fin = time.ticks_add(ahora, llegada + config.TIEMPO_COMPUERTA_CERRADA_MS)
        COMPUERTA[color].programar(inicio, fin)
        finales_pendientes.append(fin)
    else:
        # Verde: termina cuando ya pasó la última compuerta
        finales_pendientes.append(time.ticks_add(ahora, TIEMPO["ROJO"] + config.ANTICIPO_CIERRE_MS))
    return choque


def compuertas_cercanas(ms=1500):
    """True si alguna compuerta debe moverse pronto (no conviene usar WiFi en ese momento)."""
    limite = time.ticks_add(time.ticks_ms(), ms)
    for c in (compuerta_azul, compuerta_rojo):
        for ini, fin in c.intervalos:
            if time.ticks_diff(ini, limite) <= 0 and time.ticks_diff(fin, time.ticks_ms()) >= 0:
                return True
    return False


# ---------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------
def principal():
    global ultimo_color, momento_color

    pantalla.mostrar("SISTEMA INICIADO", "ESP32 LISTO")
    print("SISTEMA INICIADO")
    time.sleep(1.5)

    if config.CALIBRACION is None:
        pantalla.mostrar("FALTA CALIBRAR", "calibrar_sensor")
        print("Falta CALIBRACION en config.py. Ejecuta pruebas/calibrar_sensor.py")
        while True:
            time.sleep(1)

    if red:
        pantalla.mostrar("SISTEMA INICIADO", "Conectando WiFi")
        print("WiFi:", "conectado" if red.conectar() else "sin conexion (se reintentara)")

    banda_encendida = None      # fuerza a mostrar el estado en la primera vuelta
    errores_seguidos = 0
    en_error = False
    candidato = None
    repeticiones = 0
    objeto_en_sensor = False
    vacias_seguidas = 0

    while True:
        ahora = time.ticks_ms()

        # 1) Compuertas: se mueven según lo programado
        for c in (compuerta_azul, compuerta_rojo):
            c.actualizar(ahora)

        # 2) Fin de clasificaciones
        for fin in finales_pendientes[:]:
            if time.ticks_diff(ahora, fin) >= 0:
                finales_pendientes.remove(fin)
                mostrar_temporal("CLASIFICACION", "REALIZADA", 900)

        # 3) Interruptor físico
        encendido = interruptor.encendido()
        if encendido != banda_encendida:
            banda_encendida = encendido
            if encendido:
                en_error = False
                errores_seguidos = 0
                motor.avanzar()
                mostrar_temporal("BANDA ENCENDIDA", linea_conteo(), 1200)
                print("BANDA ENCENDIDA")
            else:
                detener_todo()
                pantalla.mostrar("BANDA APAGADA", linea_conteo())
                print("BANDA APAGADA")

        if not banda_encendida:
            time.sleep_ms(30)
            continue

        # 4) Lectura del sensor (con manejo de errores)
        lectura = sensor.leer()
        if lectura is None:
            errores_seguidos += 1
            if errores_seguidos >= config.ERRORES_PARA_ALARMA and not en_error:
                en_error = True
                detener_todo()       # sin sensor no se puede clasificar: se detiene la banda
                pantalla.mostrar("ERROR DE SENSOR", "REVISAR CONEXION")
                print("ERROR DE SENSOR: banda detenida")
            time.sleep_ms(200 if en_error else 10)
            continue

        errores_seguidos = 0
        if en_error:
            en_error = False
            motor.avanzar()
            mostrar_temporal("SENSOR OK", "BANDA ENCENDIDA", 1200)
            print("Sensor recuperado, banda en marcha")

        color = clasificar(lectura, config.CALIBRACION)

        # 5) Detección sin repetir el mismo objeto
        if color is None:
            vacias_seguidas += 1
            if vacias_seguidas >= 2:          # el objeto ya salió del sensor
                objeto_en_sensor = False
                candidato = None
                repeticiones = 0
        else:
            vacias_seguidas = 0
            if not objeto_en_sensor:
                if color == candidato:
                    repeticiones += 1
                else:
                    candidato = color
                    repeticiones = 1

                if repeticiones >= config.LECTURAS_IGUALES:
                    objeto_en_sensor = True   # bloqueado hasta que el cubo salga
                    if candidato in contador:
                        contador[candidato] += 1
                        ultimo_color = candidato
                        momento_color = time.ticks_ms()
                        choque = programar_clasificacion(candidato)
                        segunda = "CUBOS MUY JUNTOS" if choque else linea_conteo()
                        mostrar_temporal("COLOR: " + candidato, segunda, 1200)
                        print("Clasificado:", candidato, contador, lectura)
                        if red:
                            red.registrar(candidato, contador[candidato])
                    else:
                        mostrar_temporal("COLOR NO", "RECONOCIDO", 1200)
                        print("Color no reconocido:", lectura)

        # 6) Pantalla en reposo
        if not hay_mensaje_temporal():
            pantalla.mostrar("DETECTANDO COLOR", linea_conteo())

        # 7) WiFi solo cuando no hay compuertas por moverse
        if red and not compuertas_cercanas():
            red.atender("EN MARCHA", ultimo_color, momento_color)

        time.sleep_ms(5)


try:
    principal()
except KeyboardInterrupt:
    print("Detenido desde Thonny")
finally:
    detener_todo()
    pantalla.mostrar("BANDA APAGADA", linea_conteo())
