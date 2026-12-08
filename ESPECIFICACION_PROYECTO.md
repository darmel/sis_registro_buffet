# Especificación Técnica: Sistema de Caja Offline-First y Flexible — Buffet Peña Scout 754

## 1. Contexto y Objetivo
Desarrollar una aplicación de escritorio en **Python** (`CustomTkinter`) para gestionar las ventas del buffet durante eventos (Peña Scout 754).
El sistema debe cumplir tres pilares fundamentales:
1. **100% Offline-First:** Permite cobrar y registrar ventas sin internet, almacenando todo localmente en **SQLite** y un respaldo en **CSV**, y sincronizando en segundo plano con **Google Sheets** cuando haya conectividad.
2. **Catálogo Flexible y Dinámico:** No debe estar atado a 6 productos fijos en el código. Debe permitir cargar, editar o importar listas variables de productos (desde un archivo **CSV**, desde un **modo de carga en la app** o desde Google Sheets).
3. **Control y Seguridad Operativa:** La pestaña **Precios / Productos** debe contar con un **bloqueo con contraseña/PIN** para evitar cambios accidentales durante el turno, y la pestaña **Resumen** debe ser **estrictamente de solo lectura** (informativa).

---

## 2. Stack Tecnológico y Dependencias
* **Lenguaje:** Python 3.10+
* **Interfaz Gráfica (GUI):** `customtkinter` (tema oscuro o claro limpio, fuentes grandes, soporte para `CTkScrollableFrame` para listas dinámicas de productos).
* **Base de Datos Local:** `sqlite3` (nativo de Python).
* **Respaldo e Importación:** `csv` y `json` (nativos de Python).
* **Sincronización HTTP:** `requests` (comunicación con el Webhook de Google Apps Script).
* **Concurrencia:** `threading` (hilo daemon en segundo plano para sincronizar sin congelar la UI).
* **Empaquetado opcional:** `pyinstaller` (para compilar a un único `.exe`).

### Archivo `requirements.txt`:
```text
customtkinter>=5.2.0
requests>=2.31.0
```

---

## 3. Estructura de Archivos del Proyecto
```text
caja_buffet_pena/
├── ESPECIFICACION_PROYECTO.md   # Este documento
├── requirements.txt             # Dependencias
├── main.py                      # Interfaz gráfica (Caja, Resumen solo-lectura, Precios bloqueables)
├── database.py                  # Gestión thread-safe de SQLite, CSV backup y catálogo dinámico
├── sync.py                      # Hilo de sincronización HTTP con Google Apps Script
├── config.json                  # URL del Webhook, PIN de bloqueo y cambio inicial
├── plantilla_productos.csv      # Ejemplo de CSV para importar productos masivamente
├── ventas_pena.db               # Base de datos SQLite (autogenerada)
└── backup_ventas.csv            # Respaldo plano de ventas (autogenerado)
```

---

## 4. Modelo de Datos Flexible (SQLite)

Para que la aplicación soporte **cualquier cantidad y nombre de productos** sin romper la base de datos ni el envío a Google Sheets, se utilizará un esquema normalizado en SQLite junto con serialización JSON para el detalle de ítems.

### A. Tabla `productos` (Catálogo Dinámico)
Almacena la lista activa de productos. Puede poblarse desde la interfaz de la app, importando un CSV o descargando desde Google Sheets.
```sql
CREATE TABLE IF NOT EXISTS productos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    clave TEXT UNIQUE NOT NULL,        -- Identificador interno slug (ej: 'chori', 'gaseosa_a')
    nombre TEXT NOT NULL,              -- Nombre visible (ej: 'Chori', 'Empanada de Carne')
    tipo TEXT NOT NULL DEFAULT 'Comida', -- Tipo configurable para agrupar y ordenar
    precio REAL NOT NULL,              -- Precio unitario vigente
    stock_inicial INTEGER DEFAULT 0,   -- Stock disponible al inicio del evento
    activo INTEGER DEFAULT 1           -- 1 = Visible en Caja, 0 = Oculto/Desactivado
);
```

### B. Tabla `ordenes` (Cabecera y Detalle)
Guarda cada venta completa. El campo `items_json` almacena el diccionario exacto de cantidades vendidas (`{"chori": 2, "vino": 1, ...}`), lo que permite escalar a 5, 10 o 30 productos sin alterar la estructura de la tabla.
```sql
CREATE TABLE IF NOT EXISTS ordenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    num_orden INTEGER UNIQUE NOT NULL,
    fecha_hora TEXT NOT NULL,          -- Formato: YYYY-MM-DD HH:MM:SS
    comprador TEXT DEFAULT '',
    items_json TEXT NOT NULL,          -- JSON con {clave_producto: cantidad}
    total REAL NOT NULL,
    medio_pago TEXT NOT NULL,          -- 'Efectivo', 'Transferencia' o 'Sin pago'
    paga_con REAL,                     -- Nullable (solo Efectivo)
    vuelto REAL,                       -- Nullable (solo Efectivo)
    sincronizado INTEGER DEFAULT 0     -- 0 = Pendiente, 1 = Subido a Google Sheets
);
```

### C. Tabla `orden_modificaciones` (Auditoría de Cambios en Órdenes)
Registra todas las modificaciones y anulaciones de órdenes para auditoría.
```sql
CREATE TABLE IF NOT EXISTS orden_modificaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    orden_id INTEGER NOT NULL,         -- ID de la orden modificada
    fecha_hora TEXT NOT NULL,          -- Fecha y hora de la modificación
    accion TEXT NOT NULL,              -- 'MODIFICACION' o 'ANULACION'
    motivo TEXT NOT NULL,              -- Motivo de la modificación o anulación
    datos_anterior TEXT,               -- JSON con los datos anteriores
    datos_posterior TEXT,              -- JSON con los datos posteriores
    FOREIGN KEY (orden_id) REFERENCES ordenes(id)
);
```

### C. Formato del CSV para Carga Masiva de Productos (`plantilla_productos.csv`)
El usuario puede preparar su lista en Excel/Calc y guardarla como CSV (delimitado por comas o punto y coma; el importador en Python debe usar `csv.Sniffer()` para detectar el delimitador automáticamente):
```csv
nombre,precio,stock_inicial,tipo
Chori,3500,160,Comida
Locro,4500,90,Comida
Empanadas,1200,456,Comida
Vino,4000,40,Bebida
Gaseosa A,2000,80,Bebida
Gaseosa B,2000,80,Bebida
```

### D. Archivo `config.json`
```json
{
  "webhook_url": "PEGAR_AQUI_URL_WEB_APP_DE_APPS_SCRIPT",
  "api_key": "CLAVE_COMPARTIDA_NO_PUBLICAR",
  "pin_admin": "1234",
  "cambio_inicial": 0,
  "tipos": ["Comida", "Bebida", "Mesa Dulce"],
  "usar_checkboxes": true
}
```

---

## 5. Requerimientos Funcionales y Reglas de Negocio

La interfaz principal contará con una navegación superior por pestañas (`CTkTabview`): **1. Caja**, **2. Resumen (Solo Lectura)** y **3. Precios y Productos**.

### Pestaña 1: `Caja` (Operación de Ventas)
1. **Encabezado:**
   * **N.° de Orden** actual en grande (`MAX(num_orden) + 1`, iniciando en `1`).
   * **Semáforo de Estado:**
     * 🟢 `Online - Todo sincronizado`
     * 🟠 `Offline / Pendientes: X órdenes` + botón `"Sincronizar ahora"`.
2. **Datos del Cliente:**
   * Campo opcional: **Comprador / Mesa**.
3. **Grilla Dinámica de Productos (`CTkScrollableFrame`):**
   * Se construye dinámicamente leyendo los registros con `activo = 1` de la tabla `productos`.
   * Por cada producto muestra:
     * Checkbox de selección + **Nombre** + **Precio Unitario** + **Stock Restante** (`stock_inicial - unidades_vendidas`).
     * Botón **`-`**, campo numérico de **Cantidad** (enteros $\ge 0$) y botón **`+`**.
   * **Regla de consistencia:** Al presionar `+` desde `0` o tildar el checkbox, la cantidad pasa a `1`. Si la cantidad baja a `0`, se destilda el checkbox. No se permite cantidad $> 0$ sin checkbox marcado.
4. **Panel de Cobro:**
   * **TOTAL:** Etiqueta grande calculada en tiempo real (`SUM(cant * precio)`).
   * **Medio de Pago:** Selector obligatorio (`Efectivo` / `Transferencia` / `Sin pago`) que inicia sin selección por defecto.
     * Cuando se selecciona `Sin pago`, Comprador / Mesa es obligatorio. La orden se registra con su total, descuenta stock, no suma ingresos ni efectivo esperado y se incluye por separado en Consumo Sin Pago / Artistas.
   * **Paga con:** Campo numérico habilitado únicamente cuando `Medio de Pago == "Efectivo"`.
   * **Vuelto:** Calculado en vivo (`Paga con - Total`) cuando es `Efectivo`. Si `Paga con < Total`, se muestra en rojo como alerta.
5. **Botón `GUARDAR ORDEN` (y atajo `Ctrl+Enter`):**
   * Valida: al menos 1 ítem con cantidad $\ge 1$, `Medio de Pago` seleccionado, y si hay monto en `Paga con`, que sea $\ge Total$.
   * Guarda en `ordenes` (`sincronizado = 0`), anexa una fila legible en `backup_ventas.csv`, dispara la sincronización en segundo plano y limpia la pantalla.
   * Después de guardar correctamente, se muestra una confirmación persistente breve debajo del semáforo, indicando la orden guardada, sin requerir cerrar un diálogo. Los errores reales se muestran con un aviso modal.
   * Al elegir `Transferencia`, Tab desde el medio de pago debe llevar directamente a `GUARDAR ORDEN`. Al elegir `Efectivo`, Tab lleva a `Paga con` y el siguiente Tab lleva a `GUARDAR ORDEN`. Enter en el botón guarda la orden.

---

### Pestaña 2: `Resumen` (Estrictamente Informativa / Solo Lectura)
* **Regla de Inmutabilidad:** Todos los componentes de esta pestaña deben ser etiquetas (`CTkLabel`) o tablas de solo lectura (`state="disabled"`). **No debe existir ningún campo editable ni botón que altere datos de ventas, precios o stock** desde aquí.
* **Información mostrada (calculada en vivo desde SQLite):**
  1. **Totales Financieros:**
     * Total recaudado en **Efectivo**.
     * Total recaudado en **Transferencia**.
     * **Consumo Sin Pago / Artistas**.
     * **Total General Vendido** (solo efectivo y transferencia; excluye consumo sin pago).
     * **Arqueo de Caja Física:** `Cambio Inicial` + `Ventas en Efectivo` = `Total Efectivo Esperado en Caja` (más total de vueltos entregados).
  2. **Estado de Stock por Producto:**
     * Tabla informativa con columnas: `Producto | Precio | Stock Inicial | Vendidos | Stock Restante`.
     * Resaltado visual automático en amarillo si `Stock Restante <= 10` y en rojo si `Stock Restante <= 0`.

---

### Pestaña 3: `Precios y Productos` (Con Bloqueo de Seguridad)
Esta pestaña permite administrar el catálogo flexible, pero cuenta con un **mecanismo de bloqueo** para proteger la configuración durante el evento.

1. **Estados de Bloqueo:**
   * **Estado Bloqueado (Por defecto al iniciar la app o al pulsar `"🔒 Bloquear Edición"`):**
     * Muestra un candado cerrado y la tabla de productos en **solo lectura**.
     * Todos los botones de agregar, editar, eliminar, importar CSV o modificar cambio inicial/webhook están deshabilitados (`state="disabled"`).
     * Incluye el botón **`"🔓 Desbloquear para Editar"`**, que abre un cuadro de diálogo (`CTkInputDialog`) pidiendo el **PIN de administrador** configurado en `config.json` (por defecto `"1234"`).
   * **Estado Desbloqueado (Modo Carga / Administración):**
     * Habilita las siguientes herramientas de carga flexible:
       1. **Modo Carga Manual en la App:** Formulario rápido (`Nombre`, `Tipo`, `Precio`, `Stock Inicial`) + botón `"Agregar Producto"`. Permite editar nombre, tipo, precio y stock, activar/desactivar productos y administrar tipos y el modo de checkboxes.
       2. **Importar Lista desde CSV:** Botón `"📂 Importar CSV"` que abre un selector de archivos (`filedialog.askopenfilename`), lee el archivo CSV y permite elegir entre **Agregar/Actualizar** productos existentes o **Reemplazar** la lista completa (pidiendo confirmación).
       3. **Sincronizar desde Google Sheets:** Botón `"☁️ Traer Precios desde Google Sheets"` (consulta el `doGet` del Webhook).
       4. **Configuración de Caja y Sistema:** Campos editables para `Cambio Inicial ($)`, `URL del Webhook` y `Nuevo PIN`.
       5. **Exportación de Respaldo:** Botón `"💾 Exportar Historial Completo a CSV"`.
     * Botón destacado **`"🔒 Guardar y Bloquear"`** que persiste los cambios, refresca inmediatamente la grilla de la pestaña `Caja` y vuelve a bloquear la edición.

---

## 6. Administración y Corrección de Órdenes

Se incorpora una pestaña protegida **Órdenes** con las siguientes reglas:

* Muestra todas las órdenes, incluyendo anuladas, con número, fecha, comprador, total, medio de pago y estado.
* Al iniciar permanece protegida con el mismo PIN de administración.
* Permite editar órdenes activas: comprador, medio de pago, monto recibido, vuelto e ítems.
* Permite anular órdenes activas conservando el registro original y una razón obligatoria.
* Las modificaciones y anulaciones se auditan en `orden_modificaciones` con fecha, acción, motivo y datos anteriores/posteriores.
* Las órdenes anuladas quedan excluidas del stock, efectivo, transferencia, vuelto y totales generales.
* Toda modificación marca la orden como `sincronizado = 0`; Apps Script debe actualizar la fila existente por número de orden, no crear duplicados.
* Una orden anulada se sincroniza con estado `ANULADA` y valores financieros/productos en cero.

---

## 7. Sincronización con Google Sheets (`sync.py` + Apps Script)

### Lógica en Python (`sync.py`)
* Un hilo daemon (`threading.Thread`) mantiene viva la sincronización configurable.
* Puede ejecutarse automáticamente con cada orden, cada una cantidad configurable de minutos, cada una cantidad configurable de órdenes, o quedar completamente manual.
* El botón `Sincronizar ahora` de la pestaña Caja permite una sincronización inmediata en cualquier modo.
* Precios y Productos permite habilitar/deshabilitar la sincronización automática y seleccionar su modo desde el bloqueo administrativo.
* Consulta `SELECT * FROM ordenes WHERE sincronizado = 0 ORDER BY num_orden ASC`.
* Envía un `POST` JSON a `webhook_url` con `timeout=6` y `allow_redirects=True`.
* Si Google Apps Script responde `{"status": "ok", "procesadas": [...]}`, marca `sincronizado = 1` en SQLite y actualiza el semáforo de la UI a verde.
* Si no hay internet, captura la excepción sin interrumpir al cajero y muestra la cantidad de órdenes pendientes en el semáforo naranja.

### Código Google Apps Script (Compatible con Catálogo Flexible)
Este script recibe el `items_json` de cada orden y lo mapea automáticamente contra los encabezados de productos que existan en la fila 1 de la pestaña `Control` (desde la columna D hasta antes de `Total`), soportando tanto el formato actual como cualquier lista personalizada:

```javascript
function doPost(e) {
  try {
    const payload = JSON.parse(e.postData.contents);
    const ordenes = payload.ordenes || [];
    
    if (ordenes.length === 0) {
      return ContentService.createTextOutput(JSON.stringify({ status: 'ok', procesadas: [] }))
        .setMimeType(ContentService.MimeType.JSON);
    }

    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const hojaControl = ss.getSheetByName('Control');
    
    // Leer encabezados de la fila 1 para mapear productos dinámicamente
    const ultimaCol = hojaControl.getLastColumn();
    const encabezados = hojaControl.getRange(1, 1, 1, ultimaCol).getValues()[0];
    
    // Leer números de orden ya existentes en columna A para evitar duplicados
    const ultimaFila = hojaControl.getLastRow();
    const ordenesExistentes = new Set();
    if (ultimaFila >= 2) {
      const valoresColA = hojaControl.getRange(2, 1, ultimaFila - 1, 1).getValues();
      valoresColA.forEach(r => {
        if (r[0] !== '') ordenesExistentes.add(Number(r[0]));
      });
    }

    // Buscar primera fila libre mirando columna A
    const colOrdenes = hojaControl.getRange('A2:A').getValues();
    let filaDestino = 2;
    for (let i = 0; i < colOrdenes.length; i++) {
      if (colOrdenes[i][0] === '' || colOrdenes[i][0] === null) {
        filaDestino = i + 2;
        break;
      }
      if (i === colOrdenes.length - 1) {
        filaDestino = colOrdenes.length + 2;
      }
    }

    // Función auxiliar para normalizar texto a clave (ej: "Gaseosa A" -> "gaseosa_a")
    const aClave = (texto) => String(texto).trim().toLowerCase()
      .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");

    const procesadas = [];
    ordenes.forEach(ord => {
      const nOrden = Number(ord.num_orden);
      if (!ordenesExistentes.has(nOrden)) {
        const items = typeof ord.items_json === 'string' ? JSON.parse(ord.items_json) : (ord.items || {});
        
        // Construir fila respetando los encabezados actuales de Control
        const nuevaFila = encabezados.map(colName => {
          const claveCol = aClave(colName);
          if (claveCol === 'n_orden' || claveCol === 'no_orden') return nOrden;
          if (claveCol === 'fecha_y_hora' || claveCol === 'hora') return ord.fecha_hora;
          if (claveCol === 'comprador') return ord.comprador || '';
          if (claveCol === 'total') return Number(ord.total) || 0;
          if (claveCol === 'medio_de_pago') return ord.medio_pago;
          if (claveCol === 'paga_con') return ord.paga_con !== null && ord.paga_con !== '' ? Number(ord.paga_con) : '';
          if (claveCol === 'vuelto') return ord.vuelto !== null && ord.vuelto !== '' ? Number(ord.vuelto) : '';
          // Si coincide con algún producto del diccionario items
          return Number(items[claveCol]) || 0;
        });

        hojaControl.getRange(filaDestino, 1, 1, nuevaFila.length).setValues([nuevaFila]);
        filaDestino++;
        ordenesExistentes.add(nOrden);
      }
      procesadas.push(nOrden);
    });

    return ContentService.createTextOutput(JSON.stringify({ status: 'ok', procesadas: procesadas }))
      .setMimeType(ContentService.MimeType.JSON);

  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({ status: 'error', message: err.toString() }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}

function doGet(e) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const hojaPrecios = ss.getSheetByName('Precios');
  const ultimaFila = hojaPrecios.getLastRow();
  if (ultimaFila < 2) {
    return ContentService.createTextOutput(JSON.stringify({ status: 'ok', productos: [] }))
      .setMimeType(ContentService.MimeType.JSON);
  }
  const datos = hojaPrecios.getRange(2, 1, ultimaFila - 1, 4).getValues();
  const aClave = (texto) => String(texto).trim().toLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");

  const productos = datos
    .filter(fila => fila[0] !== '')
    .map(fila => ({
      clave: aClave(fila[0]),
      nombre: String(fila[0]).trim(),
      tipo: String(fila[3] || 'Comida').trim() || 'Comida',
      precio: Number(fila[1]) || 0,
      stock_inicial: Number(fila[2]) || 0
    }));

  return ContentService.createTextOutput(JSON.stringify({ status: 'ok', productos: productos }))
    .setMimeType(ContentService.MimeType.JSON);
}
```

---

## 7. Instrucciones para el Asistente de Código (GitHub Copilot)
1. Generar todos los archivos (`requirements.txt`, `config.json`, `plantilla_productos.csv`, `database.py`, `sync.py`, `main.py`) respetando estrictamente esta especificación.
2. Asegurar que `database.py` sea *thread-safe* mediante `threading.Lock()` y conexiones seguras para SQLite.
3. Cuando se modifiquen o importen productos en la pestaña **Precios y Productos** y se presione **"🔒 Guardar y Bloquear"**, la grilla de productos en **Caja** y las estadísticas en **Resumen** deben reconstruirse automáticamente sin necesidad de reiniciar la aplicación.
4. Garantizar que la pestaña **Resumen** sea 100% de solo lectura y que **Precios y Productos** inicie siempre bloqueada por defecto.
5. Los productos se presentan agrupados por tipo y en el orden configurado. Por defecto: `Comida`, `Bebida`, `Mesa Dulce`, pero pueden agregarse tipos personalizados como `Bebida con alcohol` o `Bebida sin alcohol`.
   * Cada producto tiene un tipo configurable desde Precios y Productos, incluido en las importaciones CSV mediante la columna `tipo`.
   * La opción `usar_checkboxes` puede habilitar o deshabilitar la selección por checkbox. Si está habilitada, el producto solo suma cuando está marcado. Si está deshabilitada, los controles de cantidad funcionan directamente y presionar `+` suma uno sin necesidad de checkbox.