"""
probar_sheets.py — Verifica la conexión con Google Sheets (no agrega registros).
Ejecutar:  python probar_sheets.py
"""
from google_sheets import GoogleSheets, SPREADSHEET_ID, NOMBRE_HOJA

s = GoogleSheets()
ok, motivo = s.configurado()
if not ok:
    raise SystemExit("NO configurado: " + motivo)

try:
    registros = s.leer_registros()
except Exception as e:
    print("ERROR al conectar:", type(e).__name__, e)
    print("- Revisa que la hoja esté compartida como Editor con el client_email de credenciales.json")
    print("- Revisa que Google Sheets API y Google Drive API estén habilitadas en el proyecto")
    raise SystemExit(1)

hoja = s._hoja
print("Conexión correcta")
print("Libro       :", hoja.spreadsheet.title)
print("ID          :", SPREADSHEET_ID)
print("Pestaña     :", NOMBRE_HOJA)
print("Encabezados :", hoja.row_values(1))
print("Registros   :", len(registros))
