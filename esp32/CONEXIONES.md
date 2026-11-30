# Banda Inteligente — Conexiones y alimentación (versión 2)

Componentes: ESP32 DevKit V1 (ESP-WROOM-32) · L298N (HW-095) · Motor TT 1:48 (3–6 V) ·
TCS3200 (GY-31) · LCD 16x2 + PCF8574 · 2× SG90 · Interruptor KCD1 SPST · Batería 8.4 V 200 mAh.

Lógica mecánica: **AZUL → compuerta 1** (la más cercana al sensor) · **ROJO → compuerta 2** · **VERDE → sigue de frente** y cae al final de la banda.

## 1. Alimentación

```
 Batería 8.4 V (+) ──┬──────────────► L298N  [12V]   (alimenta el motor)
                     │
                     └──────────────► Buck DC-DC  IN+   (ajustado a 5.0 V, ≥ 3 A)
                                          OUT+ 5V ──┬──► ESP32  [VIN]
                                                    ├──► Servo AZUL  (rojo +)
                                                    ├──► Servo ROJO  (rojo +)
                                                    ├──► LCD I2C  [VCC]
                                                    └──► Capacitor 1000 µF (+)   (picos de los servos)

 ESP32 [3V3] ───────────────────────► TCS3200 [VCC]   (3.3 V: su salida OUT es segura para el ESP32)

 Batería (−) = GND COMÚN: L298N GND · Buck IN−/OUT− · ESP32 GND · servos (café) ·
                          LCD GND · TCS3200 GND · capacitor (−) · interruptor
```

Reglas de seguridad:
- **Nunca** conectar los 8.4 V a los servos, al LCD, al sensor ni a los pines del ESP32.
- Ajustar el buck a **5.0 V con multímetro ANTES** de conectarle algo.
- **Todas las tierras unidas**; sin GND común el L298N y los servos no obedecen al ESP32.
- L298N: dejar el jumper **5V-EN puesto** (su regulador 78M05 alimenta su propia lógica).
  **No conectar nada a su borne de 5V** (si se le conecta el buck, dos fuentes se pelean).
- L298N: **quitar el jumper ENA** (ENA lo controla el GPIO27 con PWM).
- Al programar por USB, **desconectar el cable buck → VIN** (deja GND conectado) para no mezclar la fuente USB con la del buck.
- Capacitor electrolítico: respetar la polaridad (franja = negativo), 16 V o más.

## 2. Tabla de conexiones (definitiva, coincide con `config.py`)

| Componente | Terminal | Se conecta a | GPIO / nivel |
|---|---|---|---|
| **TCS3200 (GY-31)** | VCC | ESP32 3V3 | 3.3 V |
| | GND | GND común | — |
| | S0 | ESP32 | GPIO 32 |
| | S1 | ESP32 | GPIO 33 |
| | S2 | ESP32 | GPIO 25 |
| | S3 | ESP32 | GPIO 26 |
| | OUT | ESP32 | GPIO 35 (solo entrada) |
| | OE | GND | (activa la salida) |
| **L298N (HW-095)** | 12V | Batería (+) 8.4 V | — |
| | GND | GND común | — |
| | 5V | **Nada** (jumper 5V-EN puesto) | — |
| | ENA | ESP32 (jumper ENA quitado) | GPIO 27 (PWM) |
| | IN1 | ESP32 | GPIO 16 |
| | IN2 | ESP32 | GPIO 17 |
| | OUT1 / OUT2 | Motor TT (los 2 cables) | — |
| | IN3, IN4, ENB, OUT3, OUT4 | Sin usar | — |
| **Servo 1 – compuerta AZUL** | Café | GND común | — |
| | Rojo | Buck 5 V | 5 V |
| | Naranja | ESP32 | GPIO 18 |
| **Servo 2 – compuerta ROJA** | Café | GND común | — |
| | Rojo | Buck 5 V | 5 V |
| | Naranja | ESP32 | GPIO 19 |
| **LCD 16x2 + PCF8574** | GND | GND común | — |
| | VCC | Buck 5 V | 5 V |
| | SDA | ESP32 | GPIO 21 |
| | SCL | ESP32 | GPIO 22 |
| **Interruptor KCD1** | Terminal 1 | ESP32 | GPIO 23 (pull-up interno) |
| | Terminal 2 | GND común | — |
| **ESP32 DevKit V1** | VIN | Buck 5 V | 5 V |
| | GND | GND común | — |
| | 3V3 | TCS3200 VCC | 3.3 V (salida) |

Notas:
- **Interruptor:** se conecta como entrada del ESP32 (no corta la batería). Así el programa detiene el motor, abre las compuertas y muestra **BANDA APAGADA**. Para desconectar la batería se retira su conector.
- **LCD a 5 V:** el módulo PCF8574 trae resistencias pull-up de 4.7 kΩ a 5 V en SDA/SCL. La corriente que entra al ESP32 queda limitada a ~0.3 mA, por lo que en la práctica funciona; la opción estrictamente correcta sería un adaptador de nivel I2C (BSS138).
- **Pines evitados a propósito:** 0, 2, 5, 12, 15 (arranque), 6–11 (memoria flash) y 34–39 para salidas (solo entrada).

## 3. Revisión de la batería (8.4 V, 200 mAh) — PENDIENTE DE VERIFICAR

| Carga | Consumo aproximado |
|---|---|
| Motor TT | 150–250 mA en marcha, ~1 A al arrancar |
| SG90 (c/u) | ~10 mA en reposo, 300–700 mA al moverse |
| ESP32 | 80–150 mA (picos de ~500 mA si usa WiFi) |
| LCD con luz | ~25 mA · TCS3200 con LEDs: ~20 mA |

- Promedio: ~0.3 A desde la batería → **200 mAh ≈ 25–35 min** de funcionamiento.
- Picos: hasta ~2 A cuando arrancan el motor y un servo al mismo tiempo.
- Si es una batería **"9 V" de NiMH** (7 celdas, 8.4 V nominales): **no es adecuada**; su voltaje cae con picos de ~0.5 A y el ESP32 se reiniciaría.
- Si es una **LiPo 2S** (7.4 V nominales, 8.4 V cargada) con **10C o más**: sirve para demostraciones cortas.
- Con 8.4 V el L298N entrega ~6.4 V al motor al 100 % (pierde ~2 V). Por eso `VELOCIDAD_MAXIMA = 85`.
- Cuando la batería se descarga, la banda se vuelve más lenta y los tiempos de las compuertas cambian. Recalibrar `TIEMPO_A_COMPUERTA_*` con la batería cargada.

## 4. Archivos en el ESP32 (Thonny)

Bibliotecas externas: **ninguna** (MicroPython ya incluye `machine`, `network` y `requests`).
Guardar en el ESP32 (*Archivo → Guardar como → Dispositivo MicroPython*):

| Archivo | Para qué |
|---|---|
| `config.py` | Pines, calibración y tiempos (único lugar para cambiarlos) |
| `hardware.py` | Clases Motor, Compuerta, SensorColor, Pantalla, Interruptor |
| `lcd_i2c.py` | Controlador del LCD con PCF8574 |
| `main.py` | Programa completo (se ejecuta solo al encender) |
| `red.py` | Solo si `USAR_WIFI = True` (envía datos a la página web) |

Los programas de `pruebas/` **no** se guardan en el ESP32: se abren en Thonny y se ejecutan con **F5**.

## 5. Orden de pruebas

1. `prueba_lcd.py` → aparece la dirección I2C y los mensajes.
2. `prueba_interruptor.py` → cambia entre ENCENDIDO y APAGADO.
3. `prueba_servos.py` → para cada servo, anotar ángulo ABIERTA y CERRADA en `config.py`.
4. `prueba_motor.py` → elegir velocidad y sentido; opción 2 mide la velocidad (mm/s).
5. `calibrar_sensor.py` → copiar el bloque `CALIBRACION` a `config.py`.
6. Calcular `TIEMPO_A_COMPUERTA_AZUL_MS` y `TIEMPO_A_COMPUERTA_ROJO_MS` = distancia (mm) / velocidad (mm/s) × 1000.
7. Guardar todo y reiniciar el ESP32 para ejecutar `main.py`.
