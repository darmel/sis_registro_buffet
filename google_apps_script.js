// Copiar todo el contenido en el editor de Google Apps Script

function doPost(e) {
  try {
    const payload = JSON.parse(e.postData.contents);
    if (!apiAutorizada(payload.api_key)) {
      return respuestaJSON({ status: 'error', message: 'Clave API inválida' });
    }
    const ordenes = payload.ordenes || [];

    if (ordenes.length === 0) {
      return respuestaJSON({ status: 'ok', procesadas: [] });
    }

    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const hojaControl = ss.getSheetByName('Control');
    if (!hojaControl) {
      throw new Error("No existe una hoja llamada 'Control'");
    }

    const ultimaCol = hojaControl.getLastColumn();
    if (ultimaCol < 1) {
      throw new Error('La hoja Control no tiene encabezados en la fila 1');
    }

    const encabezados = hojaControl.getRange(1, 1, 1, ultimaCol).getValues()[0];
    const ultimaFila = hojaControl.getLastRow();
    const ordenesExistentes = new Set();

    const filasPorOrden = new Map();
    if (ultimaFila >= 2) {
      const valoresColA = hojaControl.getRange(2, 1, ultimaFila - 1, 1).getValues();
      valoresColA.forEach((fila, index) => {
        if (fila[0] !== '') filasPorOrden.set(Number(fila[0]), index + 2);
      });
    }

    let filaDestino = 2;
    const colOrdenes = hojaControl.getRange(2, 1, Math.max(hojaControl.getMaxRows() - 1, 1), 1).getValues();
    for (let i = 0; i < colOrdenes.length; i++) {
      if (colOrdenes[i][0] === '' || colOrdenes[i][0] === null) {
        filaDestino = i + 2;
        break;
      }
      filaDestino = i + 3;
    }

    const procesadas = [];

    ordenes.forEach(ord => {
      const nOrden = Number(ord.num_orden);
      const items = typeof ord.items_json === 'string'
        ? JSON.parse(ord.items_json)
        : (ord.items || {});
      const anulada = ord.estado === 'anulada';

      const nuevaFila = encabezados.map(colName => {
        const claveCol = aClave(colName);

        if (claveCol === 'estado') return anulada ? 'ANULADA' : 'ACTIVA';
        if (anulada && (claveCol === 'total' || claveCol === 'paga_con' || claveCol === 'vuelto')) return 0;
        if (claveCol === 'n_orden' || claveCol === 'no_orden') return nOrden;
        if (claveCol === 'fecha_y_hora' || claveCol === 'hora') return ord.fecha_hora;
        if (claveCol === 'comprador') return ord.comprador || '';
        if (claveCol === 'total') return Number(ord.total) || 0;
        if (claveCol === 'medio_de_pago') return ord.medio_pago;
        if (claveCol === 'paga_con') return ord.paga_con !== null && ord.paga_con !== '' ? Number(ord.paga_con) : '';
        if (claveCol === 'vuelto') return ord.vuelto !== null && ord.vuelto !== '' ? Number(ord.vuelto) : '';
        if (anulada) return 0;

        return Number(items[claveCol]) || 0;
      });

      if (filasPorOrden.has(nOrden)) {
        const filaExistente = filasPorOrden.get(nOrden);
        hojaControl.getRange(filaExistente, 1, 1, nuevaFila.length).setValues([nuevaFila]);
      } else {
        hojaControl.getRange(filaDestino, 1, 1, nuevaFila.length).setValues([nuevaFila]);
        filasPorOrden.set(nOrden, filaDestino);
        filaDestino++;
      }

      procesadas.push(nOrden);
    });

    return respuestaJSON({ status: 'ok', procesadas: procesadas });

  } catch (err) {
    return respuestaJSON({ status: 'error', message: err.toString() });
  }
}

function doGet(e) {
  try {
    if (!apiAutorizada(e.parameter ? e.parameter.api_key : '')) {
      return respuestaJSON({ status: 'error', message: 'Clave API inválida' });
    }

    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const hojaPrecios = ss.getSheetByName('Precios');

    if (!hojaPrecios) {
      throw new Error("No existe una hoja llamada 'Precios'");
    }

    const ultimaFila = hojaPrecios.getLastRow();
    if (ultimaFila < 2) {
      return respuestaJSON({ status: 'ok', productos: [] });
    }

    const datos = hojaPrecios.getRange(2, 1, ultimaFila - 1, 4).getValues();
    const productos = datos
      .filter(fila => fila[0] !== '')
      .map(fila => ({
        clave: aClave(fila[0]),
        nombre: String(fila[0]).trim(),
        tipo: String(fila[3] || 'Comida').trim() || 'Comida',
        precio: Number(fila[1]) || 0,
        stock_inicial: Number(fila[2]) || 0
      }));

    return respuestaJSON({ status: 'ok', productos: productos });

  } catch (err) {
    return respuestaJSON({ status: 'error', message: err.toString() });
  }
}

function aClave(texto) {
  return String(texto).trim().toLowerCase()
    .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');
}

function respuestaJSON(valor) {
  return ContentService
    .createTextOutput(JSON.stringify(valor))
    .setMimeType(ContentService.MimeType.JSON);
}

function apiAutorizada(claveRecibida) {
  const claveEsperada = PropertiesService.getScriptProperties().getProperty('CAJA_API_KEY');
  if (!claveEsperada) return true;
  return String(claveRecibida || '') === String(claveEsperada);
}
