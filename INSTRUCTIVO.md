# Instructivo de Uso — Sistema de Caja Buffet Peña Scout 754

Este instructivo explica cómo usar la aplicación en un evento. Está pensado para dos perfiles:

- **Operador de caja:** registra ventas y consulta el resumen.
- **Administrador:** carga productos, configura precios, administra sincronización y corrige órdenes.

## 1. Inicio de la aplicación

Abre una terminal dentro de la carpeta del proyecto y ejecuta:

```bash
.venv_caja-buffet/bin/python main.py
```

Al iniciar:

- Se abre automáticamente la pestaña **Caja**.
- Precios y Productos inicia bloqueada.
- Órdenes inicia bloqueada.
- Las ventas quedan guardadas localmente aunque no haya Internet.

## 2. Pestaña Caja

### Registrar una venta

1. Si corresponde, escribe el nombre del comprador o la mesa en **Comprador / Mesa**.
2. Busca los productos organizados por tipo:
   - Comida
   - Bebida
   - Mesa Dulce
   - Otros tipos configurados por el administrador
3. Agrega cantidades:
   - **Con checkboxes habilitados:** marca el producto y luego usa `+` o `-`.
   - **Sin checkboxes:** pulsa `+` directamente para sumar uno. El botón `-` resta uno.
4. Verifica el **TOTAL**.
5. Selecciona **Efectivo**, **Transferencia** o **Sin pago**.

### Pago en efectivo

1. Selecciona **Efectivo**.
2. Pulsa `Tab` o escribe en el campo **Paga con**.
3. Ingresa el monto recibido.
4. Controla el **Vuelto** mostrado en pantalla.
5. Pulsa `Tab` hasta llegar a **GUARDAR ORDEN** y presiona `Enter`, o usa el botón.

### Sin pago — artistas o cortesías

1. Selecciona **Sin pago**.
2. Completa obligatoriamente **Comprador / Mesa** con el nombre del artista, grupo o invitado.
3. Agrega los productos entregados.
4. Comprueba el total visible.
5. Guarda la orden normalmente.

Estas órdenes:

- Descuentan stock.
- Conservan el total en el historial.
- No suman ingresos ni efectivo esperado.
- Se muestran por separado en **Consumo Sin Pago / Artistas**.

### Pago por transferencia

1. Selecciona **Transferencia**.
2. Pulsa `Tab`; el foco irá directamente a **GUARDAR ORDEN**.
3. Presiona `Enter` o usa el botón para guardar.

También puedes guardar desde cualquier parte con `Ctrl + Enter`.

### Después de guardar

- Aparece un mensaje breve indicando la orden guardada.
- El comprador y los productos se limpian para comenzar otra venta.
- El número de orden avanza automáticamente.
- La venta queda registrada aunque falle la sincronización.

### Botón Sincronizar ahora

El botón permite enviar las órdenes pendientes cuando la sincronización automática está deshabilitada o si deseas sincronizar de inmediato.

No elimina órdenes locales ni afecta los totales del sistema.

## 3. Estado de sincronización

En la parte superior se muestra el estado:

- **Verde:** todo está sincronizado.
- **Naranja:** hay órdenes pendientes o no fue posible comunicarse con Internet.
- **Sincronización deshabilitada:** las órdenes se siguen guardando localmente y deben sincronizarse manualmente.

Sincronizar no es obligatorio para cobrar. SQLite funciona como registro principal durante el evento.

## 4. Pestaña Resumen

La pestaña Resumen es solamente informativa.

Muestra:

- Total cobrado en efectivo.
- Total cobrado por transferencia.
- Total general vendido.
- Cambio inicial.
- Total esperado en caja.
- Vueltos entregados.
- Stock inicial de cada producto.
- Cantidad vendida.
- Stock restante.

Los colores indican el estado del stock:

- **Amarillo:** quedan 10 unidades o menos.
- **Rojo:** no quedan unidades disponibles.

No tiene campos ni botones que modifiquen datos.

## 5. Pestaña Órdenes

Esta pestaña está protegida con el PIN de administrador.

### Desbloquear

1. Pulsa **Desbloquear Órdenes**.
2. Ingresa el PIN configurado por el administrador.
3. Podrás consultar todas las órdenes cargadas.

Las órdenes anuladas siguen apareciendo en el historial para conservar trazabilidad.

### Editar una orden

Usa **Editar** cuando una venta fue cargada pero contiene un dato incorrecto.

Puedes cambiar:

- Comprador o mesa.
- Medio de pago.
- Monto recibido cuando fue efectivo.
- Cantidades de productos.

Al guardar:

- Se recalcula el total y el vuelto.
- Se recalcula el stock vendido.
- Se recalculan todos los totales de Resumen.
- Se conserva el número de orden original.
- Se guarda el motivo de la modificación.
- La modificación queda pendiente de sincronización si corresponde.

Es obligatorio indicar el motivo de la corrección.

### Anular una orden

Usa **Anular** si una venta fue cargada por error y no ocurrió realmente.

1. Pulsa **Anular**.
2. Escribe el motivo.
3. Confirma la operación.

Una orden anulada:

- Sigue visible en el historial.
- Se marca como **ANULADA**.
- Deja de contar en efectivo, transferencia, vuelto, total y stock.
- Se conserva el registro anterior para auditoría.
- Se marca para sincronización si la sincronización está habilitada.

No elimines ni borres órdenes manualmente de SQLite o Google Sheets.

## 6. Pestaña Precios y Productos

Esta pestaña está bloqueada al iniciar.

### Desbloquear para editar

1. Pulsa **Desbloquear para Editar**.
2. Ingresa el PIN de administrador.

### Agregar un producto

1. Ingresa Nombre.
2. Selecciona Tipo.
3. Ingresa Precio.
4. Ingresa Stock Inicial.
5. Pulsa **Agregar Producto**.

Tipos iniciales disponibles:

- Comida
- Bebida
- Mesa Dulce

El administrador puede agregar otros tipos, por ejemplo:

- Bebida con alcohol
- Bebida sin alcohol
- Postres

### Modificar productos cargados

Desde la tabla puedes modificar:

- Nombre.
- Tipo.
- Precio.
- Stock inicial.
- Estado Visible.

Para quitar un producto temporalmente de Caja, desmarca **Visible**. No hace falta borrarlo.

### Configurar tipos

En el campo de tipos separados por comas puede cargar una lista nueva, por ejemplo:

```text
Comida, Bebida, Mesa Dulce, Bebida con alcohol, Bebida sin alcohol
```

Luego pulsa **Guardar y Bloquear** para aplicar los cambios.

### Configurar checkboxes

La opción **Usar checkboxes en Caja** controla cómo se agregan productos:

- **Habilitada:** se debe marcar el producto antes de usar cantidades.
- **Deshabilitada:** pulsar `+` agrega uno directamente sin marcar nada.

## 7. Carga masiva desde CSV

1. Prepara un archivo CSV con estas columnas:

```text
nombre,precio,stock_inicial,tipo
Chori,3500,160,Comida
Gaseosa A,2500,80,Bebida
Locro,5000,90,Comida
```

2. Pulsa **Importar CSV**.
3. Selecciona el archivo.
4. Indica si deseas:
   - **Agregar o actualizar:** conserva productos no incluidos en el archivo.
   - **Reemplazar:** sustituye la lista completa.

El sistema acepta archivos separados por coma, punto y coma o tabulación.

## 8. Traer precios desde Google Sheets

Pulsa **Traer desde Sheets** para descargar el catálogo configurado en la hoja `Precios`.

La hoja debe tener estas columnas en la fila 1:

```text
Nombre | Precio | Stock Inicial | Tipo
```

Ejemplo:

```text
Chori | 3500 | 160 | Comida
Gaseosa A | 2500 | 80 | Bebida
Locro | 5000 | 90 | Comida
```

Esta descarga reemplaza o actualiza el catálogo local según el flujo configurado.

## 9. Configuración de caja

Desde Precios y Productos también pueden cambiarse:

- Cambio inicial.
- URL del webhook.
- PIN de administrador.
- Configuración de sincronización.

Cuando termines, pulsa **Guardar y Bloquear** para aplicar los cambios.

## 10. Configuración de sincronización

La opción **Habilitar** activa o desactiva la sincronización automática.

Si está deshabilitada:

- Puedes seguir cobrando.
- Las órdenes se guardan localmente.
- Las órdenes pendientes no se envían automáticamente.
- El botón **Sincronizar ahora** sigue disponible.

Modos disponibles:

- **Cada orden:** sincroniza después de cada venta.
- **Cada tiempo:** sincroniza cada una cantidad definida de minutos.
- **Cada órdenes:** sincroniza cuando se acumula una cantidad definida de órdenes pendientes.
- **Manual:** no sincroniza automáticamente.

Campos:

- **Minutos:** intervalo para el modo Cada tiempo.
- **Órdenes:** cantidad pendiente para el modo Cada órdenes.

Recomendación operativa:

- Durante una prueba o una conexión lenta, deshabilita la sincronización automática.
- Usa **Sincronizar ahora** cuando haya buena conexión.
- Mantén el modo manual si necesitas evitar retrasos durante el turno.

## 11. Exportar historial

Desde Precios y Productos puedes pulsar **Exportar Historial**.

Se descargará un archivo CSV con todas las órdenes registradas, incluyendo sus datos y estado de sincronización.

## 12. Fallos habituales

### La aplicación indica Offline o Pendientes

Causas posibles:

- No hay Internet.
- La URL del webhook no está configurada.
- Apps Script no está publicado como aplicación web.
- La hoja no tiene las hojas `Precios` o `Control`.

Las ventas seguirán guardándose localmente.

### Una orden no se sincroniza

1. Despliega nuevamente el Apps Script con una nueva versión.
2. Confirma que la hoja `Control` tenga encabezados.
3. Usa **Sincronizar ahora**.
4. Si persiste, exporta el historial como respaldo.

### Un producto no aparece en Caja

Puede estar:

- Desactivado en Precios y Productos.
- Oculto por configuración Visible.
- Cargado desde Sheets sin haber pulsado **Traer desde Sheets**.

### No puedo editar precios u órdenes

La edición está bloqueada por seguridad. Pulsa el botón de desbloqueo correspondiente e ingresa el PIN.

## 13. Copias y respaldo

Se generan automáticamente:

- `ventas_pena.db`: base SQLite local.
- `backup_ventas.csv`: respaldo plano de ventas.

Se recomienda:

- Exportar el historial completo al finalizar el evento.
- Conservar una copia de la carpeta del proyecto.
- No borrar ni editar manualmente `ventas_pena.db` ni `backup_ventas.csv`.
