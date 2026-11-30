# Banda Inteligente — Monitor de Clasificación

Página web **de solo lectura** para observar la banda transportadora clasificadora por color.

```
ESP32 (MicroPython) --HTTP--> app.py (Flask) --Sheets API--> Hoja "Registros"
                                   |
                                   +--> Página web (consulta cada 5 s)
```

## Estructura

```
banda_inteligente/
├── app.py               Servidor Flask (rutas para el ESP32 y la página)
├── google_sheets.py     Lectura/escritura en Google Sheets (pon aquí el SPREADSHEET_ID)
├── credenciales.json    <- TÚ lo colocas (cuenta de servicio). No se sube a ningún lado.
├── requirements.txt
├── templates/index.html
├── static/styles.css
├── static/app.js
└── esp32/               Código para copiar a Thonny (ver esp32/CONEXIONES.md)
    ├── config.py, hardware.py, lcd_i2c.py, main.py, red.py
    └── pruebas/         Programas de prueba (se ejecutan con F5, no se guardan en el ESP32)
```

## 1. Configurar Google Sheets API (una sola vez)

1. Entra a https://console.cloud.google.com y crea un proyecto (ej. `banda-inteligente`).
2. **APIs y servicios > Biblioteca**: habilita **Google Sheets API** y **Google Drive API**.
3. **APIs y servicios > Credenciales > Crear credenciales > Cuenta de servicio**. Ponle un nombre y termina.
4. Abre la cuenta de servicio > pestaña **Claves > Agregar clave > Crear clave nueva > JSON**.
   Se descarga un archivo: renómbralo a `credenciales.json` y ponlo en esta carpeta.
5. Crea una hoja de cálculo en Google Sheets (ej. "Banda Inteligente").
6. Botón **Compartir**: agrega el correo de la cuenta de servicio
   (está en `credenciales.json`, campo `client_email`) como **Editor**.
7. Copia el ID de la URL de la hoja (`https://docs.google.com/spreadsheets/d/ESTE_ES_EL_ID/edit`)
   y pégalo en `SPREADSHEET_ID` dentro de `google_sheets.py`.

La pestaña **Registros** y sus encabezados `ID | COLOR | CANTIDAD | FECHA | HORA` se crean solos la primera vez.

## 2. Ejecutar el servidor

```bash
pip install -r requirements.txt
python app.py
```

- En tu PC: http://localhost:5000
- Desde el celular u otra PC en la misma red: `http://<IP-de-tu-PC>:5000` (la IP sale con `ipconfig`).
  Si no abre, permite Python en el Firewall de Windows (red privada).
- Para ver el diseño sin hardware ni Sheets: http://localhost:5000/?demo=1 (los datos son ficticios y la página lo indica).

## 3. ESP32 (Thonny)

La configuración de hardware actual (L298N, TCS3200, 2 servos, LCD I2C e interruptor),
la tabla de pines, la alimentación y el orden de pruebas están en **`esp32/CONEXIONES.md`**.
Los pines y la calibración se cambian solo en `esp32/config.py`.

## Rutas del servidor

| Método | Ruta | Uso |
|---|---|---|
| GET | `/` | Página de monitoreo |
| GET | `/api/datos` | Registros, totales y estados (lo usa la página) |
| POST | `/api/registro` | El ESP32 envía `{"color": "ROJO", "cantidad": 3, "retraso_s": 0}` con cabecera `X-Clave` |
| POST | `/api/latido` | Señal de vida del ESP32 cada 10 s (solo en memoria) |

## Qué significa cada estado en la página

- **Sin conexión con el servidor**: `app.py` no está corriendo o la red falla. Se conservan los últimos datos.
- **Google Sheets no está configurado**: falta `credenciales.json` o el `SPREADSHEET_ID`.
- **No se pudo acceder a Google Sheets**: credenciales inválidas, hoja no compartida o sin Internet.
- **Aún no hay clasificaciones registradas**: todo funciona, pero la hoja está vacía.
- **ESP32 sin señal**: no llegó ningún latido en los últimos 25 s.

Los totales se calculan contando las filas de la hoja, así que siempre coinciden con Google Sheets.
La columna CANTIDAD guarda el conteo de ese color en el ESP32 (el mismo que muestra la LCD); se reinicia si el ESP32 se reinicia.
