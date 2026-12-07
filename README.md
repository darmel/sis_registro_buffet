# Caja Buffet Peña Scout 754

Aplicación de escritorio offline-first para registrar ventas de buffet, administrar productos y sincronizar operaciones con Google Sheets.

## Características

- Registro de ventas sin Internet mediante SQLite y CSV.
- Catálogo dinámico de productos.
- Stock, efectivo, transferencias y vueltos calculados desde las órdenes.
- Resumen de solo lectura.
- Administración protegida por PIN.
- Corrección y anulación de órdenes con auditoría.
- Sincronización manual o automática configurable.
- Protección opcional mediante clave API compartida.

## Requisitos

- Python 3.10 o superior.
- Linux, Windows o macOS con Tkinter disponible.
- Cuenta de Google para sincronizar con Sheets, opcional.

## Instalación

```bash
python3 -m venv .venv_caja-buffet
source .venv_caja-buffet/bin/activate
python -m pip install -r requirements.txt
```

En Windows, activar el entorno con:

```bat
.venv_caja-buffet\Scripts\activate
```

## Primer inicio

Si `config.json` no existe, la aplicación copia automáticamente `config.example.json`.

Ejecutar:

```bash
python main.py
```

La aplicación crea automáticamente:

- `ventas_pena.db`
- `backup_ventas.csv`

Estos archivos están excluidos de Git y contienen datos locales del evento.

## Configuración local

Editar `config.json`, que no debe subirse a GitHub:

```json
{
  "webhook_url": "",
  "api_key": "",
  "pin_admin": "CAMBIAR_ESTE_PIN",
  "cambio_inicial": 0,
  "tipos": ["Comida", "Bebida", "Mesa Dulce"],
  "usar_checkboxes": true,
  "sync_enabled": false,
  "sync_mode": "manual",
  "sync_interval_minutes": 15,
  "sync_every_orders": 10
}
```

Campos:

- `webhook_url`: URL `/exec` de Google Apps Script.
- `api_key`: clave compartida entre la aplicación y Apps Script.
- `pin_admin`: PIN para administrar productos y órdenes.
- `cambio_inicial`: efectivo disponible antes de comenzar.
- `tipos`: tipos iniciales del catálogo.
- `usar_checkboxes`: selección por checkbox en Caja.
- `sync_enabled`: habilita sincronización automática.
- `sync_mode`: `manual`, `cada_orden`, `cada_tiempo` o `cada_ordenes`.
- `sync_interval_minutes`: minutos entre sincronizaciones.
- `sync_every_orders`: órdenes pendientes necesarias para sincronizar.

Puede dejarse `webhook_url` vacío y usar la aplicación completamente offline.

## Configuración de Google Sheets

### 1. Crear la hoja

Crear una hoja con estas pestañas:

- `Control`
- `Precios`

En `Precios`, fila 1:

```text
Nombre | Precio | Stock Inicial | Tipo
```

Ejemplo:

```text
Chori | 3500 | 160 | Comida
Gaseosa A | 2500 | 80 | Bebida
Locro | 5000 | 90 | Comida
```

En `Control`, la fila 1 debe contener al menos:

```text
N Orden | Fecha y Hora | Comprador | Total | Medio de Pago | Paga Con | Vuelto | Estado
```

Los nombres de los productos pueden agregarse como columnas posteriores. El Apps Script normaliza nombres y acentos para relacionarlos con el catálogo.

### 2. Crear Apps Script

1. Abrir la hoja.
2. Elegir **Extensiones > Apps Script**.
3. Reemplazar el contenido por `google_apps_script.js`.
4. Guardar.

### 3. Configurar la clave API

En Apps Script:

1. Abrir **Configuración del proyecto**.
2. Agregar una propiedad de script:
   - Nombre: `CAJA_API_KEY`
   - Valor: una clave larga y aleatoria.

La misma clave debe escribirse en `config.json`, dentro de `api_key`.

Ejemplo de clave:

```text
CambiarPorUnaClaveAleatoriaDeAlMenos32Caracteres
```

No publicar esta clave en GitHub ni compartirla públicamente.

Para generar una clave en Linux o macOS:

```bash
openssl rand -hex 32
```

### 4. Implementar el webhook

1. Elegir **Implementar > Nueva implementación**.
2. Tipo: **Aplicación web**.
3. Ejecutar como: **yo**.
4. Quién tiene acceso: **Cualquier persona**.
5. Implementar y autorizar.
6. Copiar la URL que termina en `/exec`.

Si se modifica el script, crear una nueva implementación o una nueva versión de la implementación existente.

### 5. Configurar la aplicación

Una opción es editar `config.json`. También puede configurarse desde **Precios y Productos**, desbloqueando con el PIN:

- URL del webhook.
- Clave API.
- Cambio inicial.
- PIN.
- Sincronización.

## Seguridad antes de publicar

Antes de subir a GitHub:

1. No subir `config.json`.
2. No subir `ventas_pena.db`.
3. No subir `backup_ventas.csv`.
4. No subir `_respaldo_app_original/`.
5. Cambiar el PIN predeterminado.
6. Usar una clave API propia y distinta para cada instalación.
7. No publicar capturas que muestren claves o URLs reales.

El repositorio ya incluye reglas en `.gitignore` para excluir configuraciones y datos locales.

## Uso básico

Consultar `INSTRUCTIVO.md` para instrucciones completas destinadas al operador de caja y al administrador.

## Pruebas

```bash
source .venv_caja-buffet/bin/activate
python -m unittest discover -s tests -v
```

## Archivos locales que no deben versionarse

- `config.json`
- `ventas_pena.db`
- `backup_ventas.csv`
- `_respaldo_app_original/`
- `.venv_caja-buffet/`

## Licencia

Consultar `LICENSE`.
