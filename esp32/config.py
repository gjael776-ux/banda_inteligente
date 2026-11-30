# =====================================================================
# config.py — Pines y ajustes de la Banda Inteligente (ESP32 DevKit V1)
#
# ESTE ES EL ÚNICO LUGAR DONDE SE DEFINEN LOS PINES.
# Las pruebas y main.py lo importan, así el código siempre coincide
# con la tabla de conexiones de CONEXIONES.md.
# =====================================================================

# ---------------------------------------------------------------------
# PINES (GPIO)
# ---------------------------------------------------------------------
# Sensor de color TCS3200 / GY-31 (alimentado a 3.3 V)
PIN_S0 = 32
PIN_S1 = 33
PIN_S2 = 25
PIN_S3 = 26
PIN_OUT = 35          # solo entrada; recibe la frecuencia del sensor

# Puente H L298N (HW-095), canal A -> motor TT
PIN_ENA = 27          # PWM de velocidad (quitar el jumper ENA del módulo)
PIN_IN1 = 16
PIN_IN2 = 17

# Servomotores SG90
PIN_SERVO_AZUL = 18   # compuerta 1 (la más cercana al sensor)
PIN_SERVO_ROJO = 19   # compuerta 2 (la más lejana)

# LCD 16x2 con adaptador I2C PCF8574
PIN_SDA = 21
PIN_SCL = 22
LCD_DIRECCION = None  # None = la detecta sola (normalmente 0x27 o 0x3F)

# Interruptor basculante KCD1 (entre el GPIO y GND, pull-up interno)
PIN_INTERRUPTOR = 23  # cerrado (ON) = 0 = banda encendida

# ---------------------------------------------------------------------
# MOTOR
# ---------------------------------------------------------------------
# El L298N pierde ~2 V: con 8.4 V en la entrada llegan ~6.4 V al motor
# al 100 %. El TT es de 3-6 V, por eso no conviene pasar de ~85 %.
VELOCIDAD_BANDA = 70          # % de PWM (ajustar en la prueba del motor)
VELOCIDAD_MAXIMA = 85         # límite de seguridad
SENTIDO_INVERTIDO = False     # True si la banda avanza al revés

# ---------------------------------------------------------------------
# SERVOS (ajustar con pruebas/prueba_servos.py)
# ABIERTA = brazo paralelo a la banda (los cubos pasan)
# CERRADA = brazo cruzado en diagonal (desvía el cubo al canal)
# ---------------------------------------------------------------------
SERVO_AZUL_ABIERTA = 0
SERVO_AZUL_CERRADA = 60
SERVO_ROJO_ABIERTA = 0
SERVO_ROJO_CERRADA = 60

# ---------------------------------------------------------------------
# TIEMPOS DE RECORRIDO (ms desde que el sensor confirma el color)
# tiempo = distancia sensor->compuerta (mm) / velocidad banda (mm/s) * 1000
# Medir la velocidad con pruebas/prueba_motor.py (opción 2).
# ---------------------------------------------------------------------
TIEMPO_A_COMPUERTA_AZUL_MS = 800     # AJUSTAR con tu medición
TIEMPO_A_COMPUERTA_ROJO_MS = 1600    # AJUSTAR con tu medición
ANTICIPO_CIERRE_MS = 400             # la compuerta se cierra antes de que llegue el cubo
TIEMPO_COMPUERTA_CERRADA_MS = 1500   # tiempo que el brazo permanece cruzado

# ---------------------------------------------------------------------
# SENSOR DE COLOR — CALIBRACIÓN
# NO inventar estos valores: pegarlos tal como los imprime
# pruebas/calibrar_sensor.py con TU banda, TUS cubos y TU iluminación.
# Cada valor es la frecuencia en Hz de los filtros (R, G, B, Claro).
# ---------------------------------------------------------------------
CALIBRACION = None
# Ejemplo del formato que imprime calibrar_sensor.py (NO usar estos números):
# CALIBRACION = {
#     "BANDA": (1200, 1100, 1400, 4200),
#     "ROJO":  (5200, 1500, 2000, 9000),
#     "AZUL":  (1800, 2600, 5400, 9800),
#     "VERDE": (2000, 4300, 2900, 9600),
# }

UMBRAL_OBJETO = 0.35        # el canal claro debe subir 35 % sobre la banda para "ver" un objeto
DISTANCIA_MAXIMA = 0.12     # distancia máxima al color calibrado (si es mayor -> no reconocido)
LECTURAS_IGUALES = 2        # lecturas seguidas iguales para confirmar el color
ERRORES_PARA_ALARMA = 5     # lecturas fallidas seguidas para mostrar ERROR DE SENSOR

# ---------------------------------------------------------------------
# WIFI / PÁGINA DE MONITOREO (opcional; la banda funciona sin esto)
# ---------------------------------------------------------------------
USAR_WIFI = False
WIFI_SSID = "TU_RED_WIFI"
WIFI_CLAVE = "TU_CONTRASENA"
SERVIDOR = "http://192.168.1.100:5000"   # IP de la PC que ejecuta app.py
CLAVE_SERVIDOR = "banda2026"             # igual que CLAVE_ESP32 en app.py
