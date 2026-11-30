"""
google_sheets.py
Acceso a la hoja de cálculo de Google donde se guardan los registros de la banda.

Hoja "Registros" con las columnas (fila 1):
    ID | COLOR | CANTIDAD | FECHA | HORA

- ID, FECHA y HORA los genera el servidor (el ESP32 no tiene reloj).
- COLOR y CANTIDAD los envía el ESP32.
- Las credenciales (credenciales.json) solo se leen aquí, en el servidor.
  Nunca se envían al navegador.
"""

import os
import threading
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# ------------------------------------------------------------------
# CONFIGURACIÓN  (edita SPREADSHEET_ID con el ID de tu hoja)
# ------------------------------------------------------------------
CARPETA = os.path.dirname(os.path.abspath(__file__))
# En la laptop el archivo está en la carpeta del proyecto.
# En Render se sube como "Secret File" y queda en /etc/secrets/credenciales.json
CREDENCIALES = os.path.join(CARPETA, "credenciales.json")
if not os.path.exists(CREDENCIALES) and os.path.exists("/etc/secrets/credenciales.json"):
    CREDENCIALES = "/etc/secrets/credenciales.json"

# El ID está en la URL de la hoja:
# https://docs.google.com/spreadsheets/d/ESTE_ES_EL_ID/edit
SPREADSHEET_ID = "1fqks9BVvlz5hcKVdKV2RwwBzvLcJI5EQhLWytBw03ww"

NOMBRE_HOJA = "Registros"
ENCABEZADOS = ["ID", "COLOR", "CANTIDAD", "FECHA", "HORA"]
COLORES_VALIDOS = ("ROJO", "AZUL", "VERDE")
try:
    ZONA_HORARIA = ZoneInfo("America/Mexico_City")
except Exception:
    # Windows sin el paquete tzdata: México centro es UTC-6 fijo (sin horario de verano desde 2022)
    ZONA_HORARIA = timezone(timedelta(hours=-6), "CST")


class SheetsNoConfigurado(Exception):
    """Falta credenciales.json o el ID de la hoja."""


class GoogleSheets:
    def __init__(self):
        self._hoja = None
        self._lock = threading.Lock()

    # -------------------------- conexión --------------------------
    def configurado(self):
        """Devuelve (True, '') o (False, motivo) sin conectarse a Google."""
        if not os.path.exists(CREDENCIALES):
            return False, "Falta el archivo credenciales.json en la carpeta del proyecto."
        if not SPREADSHEET_ID or SPREADSHEET_ID.startswith("PEGA_AQUI"):
            return False, "Falta poner el SPREADSHEET_ID en google_sheets.py."
        return True, ""

    def _obtener_hoja(self):
        if self._hoja is not None:
            return self._hoja

        ok, motivo = self.configurado()
        if not ok:
            raise SheetsNoConfigurado(motivo)

        import gspread  # se importa aquí para que la página cargue aunque falte la librería

        cliente = gspread.service_account(filename=CREDENCIALES)
        libro = cliente.open_by_key(SPREADSHEET_ID)
        try:
            hoja = libro.worksheet(NOMBRE_HOJA)
        except gspread.WorksheetNotFound:
            hoja = libro.add_worksheet(title=NOMBRE_HOJA, rows=1000, cols=len(ENCABEZADOS))

        # Si la hoja está vacía, escribe los encabezados
        if not hoja.row_values(1):
            hoja.append_row(ENCABEZADOS, value_input_option="RAW")

        self._hoja = hoja
        return hoja

    def _reiniciar(self):
        """Si falla una llamada, la próxima vez se vuelve a conectar."""
        self._hoja = None

    # -------------------------- lectura ---------------------------
    def leer_registros(self):
        """Lista de registros (dict) en el orden de la hoja (más antiguo primero)."""
        with self._lock:
            try:
                filas = self._obtener_hoja().get_all_values()
            except SheetsNoConfigurado:
                raise
            except Exception:
                self._reiniciar()
                raise

        registros = []
        for fila in filas[1:]:  # salta encabezados
            fila = (fila + [""] * 5)[:5]
            if not any(c.strip() for c in fila):
                continue
            color = fila[1].strip().upper()
            registros.append({
                "id": _a_entero(fila[0]),
                "color": color,
                "cantidad": _a_entero(fila[2]),
                "fecha": fila[3].strip(),
                "hora": fila[4].strip(),
            })
        return registros

    # -------------------------- escritura -------------------------
    def agregar_registro(self, color, cantidad, retraso_s=0):
        """
        Agrega una fila nueva y la devuelve como dict.
        retraso_s: segundos que pasaron entre la detección y el envío
        (si el ESP32 tuvo que reintentar), para guardar la hora real.
        """
        momento = datetime.now(ZONA_HORARIA) - timedelta(seconds=max(0, retraso_s))

        with self._lock:
            try:
                hoja = self._obtener_hoja()
                ids = hoja.col_values(1)[1:]  # columna ID sin encabezado
                ultimo_id = max((_a_entero(x) or 0 for x in ids), default=0)
                nuevo = {
                    "id": ultimo_id + 1,
                    "color": color,
                    "cantidad": cantidad,
                    "fecha": momento.strftime("%d/%m/%Y"),
                    "hora": momento.strftime("%H:%M:%S"),
                }
                hoja.append_row(
                    [nuevo["id"], nuevo["color"], nuevo["cantidad"], nuevo["fecha"], nuevo["hora"]],
                    value_input_option="RAW",
                )
                return nuevo
            except SheetsNoConfigurado:
                raise
            except Exception:
                self._reiniciar()
                raise


def _a_entero(valor):
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return None
