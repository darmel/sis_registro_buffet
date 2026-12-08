"""Persistencia SQLite thread-safe y exportaciones CSV."""

from __future__ import annotations

import csv
import json
import sqlite3
import threading
from pathlib import Path
from typing import Iterable


def slugify(text: str) -> str:
    import re
    import unicodedata

    value = unicodedata.normalize("NFD", str(text).strip())
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    value = re.sub(r"[^a-zA-Z0-9]+", "_", value.lower()).strip("_")
    return value or "producto"


class Database:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.db_path = base_dir / "ventas_pena.db"
        self.backup_path = base_dir / "backup_ventas.csv"
        self.lock = threading.RLock()
        self._initialize()
        self._ensure_backup_header()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self.lock:
            with self._connect() as connection:
                connection.executescript("""
                    CREATE TABLE IF NOT EXISTS productos (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        clave TEXT UNIQUE NOT NULL,
                        nombre TEXT NOT NULL,
                        tipo TEXT DEFAULT 'Comida',
                        precio REAL NOT NULL,
                        stock_inicial INTEGER DEFAULT 0,
                        activo INTEGER DEFAULT 1
                    );

                    CREATE TABLE IF NOT EXISTS ordenes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        num_orden INTEGER UNIQUE NOT NULL,
                        fecha_hora TEXT NOT NULL,
                        comprador TEXT DEFAULT '',
                        items_json TEXT NOT NULL,
                        total REAL NOT NULL,
                        medio_pago TEXT NOT NULL,
                        paga_con REAL,
                        vuelto REAL,
                        sincronizado INTEGER DEFAULT 0
                    );

                    CREATE INDEX IF NOT EXISTS idx_ordenes_sincronizado
                    ON ordenes(sincronizado, num_orden);
                """)
                columns = {row[1] for row in connection.execute("PRAGMA table_info(productos)").fetchall()}
                if "tipo" not in columns:
                    connection.execute("ALTER TABLE productos ADD COLUMN tipo TEXT DEFAULT 'Comida'")
                connection.execute("UPDATE productos SET tipo = 'Comida' WHERE tipo IS NULL OR TRIM(tipo) = ''")

                order_columns = {row[1] for row in connection.execute("PRAGMA table_info(ordenes)").fetchall()}
                if "estado" not in order_columns:
                    connection.execute("ALTER TABLE ordenes ADD COLUMN estado TEXT DEFAULT 'activa'")
                if "modificado_en" not in order_columns:
                    connection.execute("ALTER TABLE ordenes ADD COLUMN modificado_en TEXT")
                if "motivo_modificacion" not in order_columns:
                    connection.execute("ALTER TABLE ordenes ADD COLUMN motivo_modificacion TEXT DEFAULT ''")
                connection.execute("UPDATE ordenes SET estado = 'activa' WHERE estado IS NULL OR TRIM(estado) = ''")

                connection.executescript("""
                    CREATE TABLE IF NOT EXISTS orden_modificaciones (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        num_orden INTEGER NOT NULL,
                        fecha_hora TEXT NOT NULL,
                        accion TEXT NOT NULL,
                        motivo TEXT DEFAULT '',
                        antes_json TEXT NOT NULL,
                        despues_json TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_modificaciones_orden
                    ON orden_modificaciones(num_orden, fecha_hora);
                """)

    def _ensure_backup_header(self) -> None:
        if not self.backup_path.exists():
            with self.backup_path.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(["num_orden", "fecha_hora", "comprador", "items_json", "total", "medio_pago", "paga_con", "vuelto", "sincronizado"])

    def get_products(self, only_active: bool = False) -> list[dict]:
        query = "SELECT * FROM productos"
        if only_active:
            query += " WHERE activo = 1"
        query += " ORDER BY nombre COLLATE NOCASE"
        with self.lock:
            with self._connect() as connection:
                return [dict(row) for row in connection.execute(query).fetchall()]

    def upsert_product(self, nombre: str, precio: float, stock_inicial: int, activo: int = 1, clave: str | None = None, tipo: str = "Comida") -> dict:
        nombre = nombre.strip()
        tipo = tipo.strip() or "Comida"
        if not nombre:
            raise ValueError("El nombre del producto es obligatorio")
        clave = clave or slugify(nombre)
        with self.lock:
            with self._connect() as connection:
                connection.execute("""
                    INSERT INTO productos(clave, nombre, tipo, precio, stock_inicial, activo)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(clave) DO UPDATE SET
                        nombre = excluded.nombre,
                        tipo = excluded.tipo,
                        precio = excluded.precio,
                        stock_inicial = excluded.stock_inicial,
                        activo = excluded.activo
                """, (clave, nombre, tipo, float(precio), int(stock_inicial), int(activo)))
        return self.get_product_by_key(clave)

    def update_product(self, product_id: int, nombre: str, precio: float, stock_inicial: int, activo: int, tipo: str = "Comida") -> None:
        nombre = nombre.strip()
        tipo = tipo.strip() or "Comida"
        if not nombre:
            raise ValueError("El nombre del producto es obligatorio")
        clave = slugify(nombre)
        with self.lock:
            with self._connect() as connection:
                connection.execute("""
                    UPDATE productos
                    SET clave = ?, nombre = ?, tipo = ?, precio = ?, stock_inicial = ?, activo = ?
                    WHERE id = ?
                """, (clave, nombre, tipo, float(precio), int(stock_inicial), int(activo), int(product_id)))

    def get_product_by_key(self, clave: str) -> dict:
        with self.lock:
            with self._connect() as connection:
                row = connection.execute("SELECT * FROM productos WHERE clave = ?", (clave,)).fetchone()
        return dict(row) if row else {}

    def replace_products(self, products: Iterable[dict]) -> None:
        items = list(products)
        with self.lock:
            with self._connect() as connection:
                connection.execute("UPDATE productos SET activo = 0")
                for item in items:
                    clave = item.get("clave") or slugify(item["nombre"])
                    tipo = str(item.get("tipo") or "Comida").strip() or "Comida"
                    connection.execute("""
                        INSERT INTO productos(clave, nombre, tipo, precio, stock_inicial, activo)
                        VALUES (?, ?, ?, ?, ?, 1)
                        ON CONFLICT(clave) DO UPDATE SET
                            nombre = excluded.nombre,
                            tipo = excluded.tipo,
                            precio = excluded.precio,
                            stock_inicial = excluded.stock_inicial,
                            activo = 1
                    """, (clave, item["nombre"].strip(), tipo, float(item["precio"]), int(item.get("stock_inicial", 0))))

    def next_order_number(self) -> int:
        with self.lock:
            with self._connect() as connection:
                row = connection.execute("SELECT COALESCE(MAX(num_orden), 0) + 1 AS siguiente FROM ordenes").fetchone()
        return int(row["siguiente"])

    def save_order(self, comprador: str, items: dict[str, int], medio_pago: str, paga_con: float | None, vuelto: float | None) -> dict:
        active = {p["clave"]: p for p in self.get_products(only_active=True)}
        clean_items = {clave: int(cantidad) for clave, cantidad in items.items() if clave in active and int(cantidad) > 0}
        if not clean_items:
            raise ValueError("Seleccione al menos un producto")
        if medio_pago not in ("Efectivo", "Transferencia", "Sin pago"):
            raise ValueError("Seleccione un medio de pago")
        if medio_pago == "Sin pago":
            if not comprador.strip():
                raise ValueError("Las órdenes Sin pago requieren Comprador / Mesa")
            paga_con = None
            vuelto = None

        total = round(sum(int(clean_items.get(p["clave"], 0)) * float(p["precio"]) for p in active.values()), 2)
        with self.lock:
            with self._connect() as connection:
                num_orden = int(connection.execute("SELECT COALESCE(MAX(num_orden), 0) + 1 AS siguiente FROM ordenes").fetchone()["siguiente"])
                import datetime
                fecha_hora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                connection.execute("""
                    INSERT INTO ordenes(num_orden, fecha_hora, comprador, items_json, total, medio_pago, paga_con, vuelto, sincronizado)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
                """, (num_orden, fecha_hora, comprador.strip(), json.dumps(clean_items, ensure_ascii=False), total, medio_pago, paga_con, vuelto))

        order = {"num_orden": num_orden, "fecha_hora": fecha_hora, "comprador": comprador.strip(), "items_json": json.dumps(clean_items, ensure_ascii=False), "total": total, "medio_pago": medio_pago, "paga_con": paga_con, "vuelto": vuelto, "sincronizado": 0}
        self._append_backup(order)
        return order

    def _append_backup(self, order: dict) -> None:
        with self.lock:
            with self.backup_path.open("a", encoding="utf-8-sig", newline="") as file:
                writer = csv.writer(file)
                writer.writerow([
                    order["num_orden"], order["fecha_hora"], order["comprador"],
                    order["items_json"], order["total"], order["medio_pago"],
                    order["paga_con"], order["vuelto"], order["sincronizado"],
                ])

    def pending_orders(self) -> list[dict]:
        with self.lock:
            with self._connect() as connection:
                rows = connection.execute("SELECT * FROM ordenes WHERE sincronizado = 0 ORDER BY num_orden ASC").fetchall()
        return [dict(row) for row in rows]

    def mark_synced(self, order_numbers: Iterable[int]) -> int:
        numbers = list(order_numbers)
        if not numbers:
            return 0
        with self.lock:
            with self._connect() as connection:
                placeholders = ",".join("?" for _ in numbers)
                cursor = connection.execute(f"UPDATE ordenes SET sincronizado = 1 WHERE num_orden IN ({placeholders})", numbers)
                return cursor.rowcount

    def pending_count(self) -> int:
        with self.lock:
            with self._connect() as connection:
                return int(connection.execute("SELECT COUNT(*) FROM ordenes WHERE sincronizado = 0").fetchone()[0])

    def summary(self, cambio_inicial: float = 0) -> dict:
        with self.lock:
            with self._connect() as connection:
                efectivo = float(connection.execute("SELECT COALESCE(SUM(total), 0) FROM ordenes WHERE estado = 'activa' AND medio_pago = 'Efectivo'").fetchone()[0])
                transferencia = float(connection.execute("SELECT COALESCE(SUM(total), 0) FROM ordenes WHERE estado = 'activa' AND medio_pago = 'Transferencia'").fetchone()[0])
                consumo_sin_pago = float(connection.execute("SELECT COALESCE(SUM(total), 0) FROM ordenes WHERE estado = 'activa' AND medio_pago = 'Sin pago'").fetchone()[0])
                total_vueltos = float(connection.execute("SELECT COALESCE(SUM(vuelto), 0) FROM ordenes WHERE estado = 'activa' AND medio_pago = 'Efectivo'").fetchone()[0])

        products = self.get_products()
        sold = self.sold_quantities()
        stock_rows = []
        for product in products:
            vendidos = sold.get(product["clave"], 0)
            restante = int(product["stock_inicial"]) - vendidos
            stock_rows.append({**product, "vendidos": vendidos, "restante": restante})

        return {
            "efectivo": efectivo,
            "transferencia": transferencia,
            "total": efectivo + transferencia,
            "efectivo_esperado": float(cambio_inicial) + efectivo,
            "vueltos": total_vueltos,
            "sin_pago": consumo_sin_pago,
            "stock": stock_rows,
        }

    def sold_quantity(self, clave: str) -> int:
        total = 0
        with self.lock:
            with self._connect() as connection:
                rows = connection.execute("SELECT items_json FROM ordenes WHERE estado = 'activa'").fetchall()
        for row in rows:
            try:
                items = json.loads(row["items_json"])
            except (json.JSONDecodeError, TypeError):
                continue
            total += int(items.get(clave, 0) or 0)
        return total

    def sold_quantities(self) -> dict[str, int]:
        totals: dict[str, int] = {}
        with self.lock:
            with self._connect() as connection:
                rows = connection.execute("SELECT items_json FROM ordenes WHERE estado = 'activa'").fetchall()
        for row in rows:
            try:
                items = json.loads(row["items_json"])
            except (json.JSONDecodeError, TypeError):
                continue
            for clave, quantity in items.items():
                totals[str(clave)] = totals.get(str(clave), 0) + int(quantity or 0)
        return totals

    def export_history(self, destination: Path) -> int:
        with self.lock:
            with self._connect() as connection:
                rows = connection.execute("SELECT * FROM ordenes ORDER BY num_orden ASC").fetchall()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["num_orden", "fecha_hora", "comprador", "items_json", "total", "medio_pago", "paga_con", "vuelto", "sincronizado"])
            for row in rows:
                writer.writerow([row[column] for column in ("num_orden", "fecha_hora", "comprador", "items_json", "total", "medio_pago", "paga_con", "vuelto", "sincronizado")])
        return len(rows)

    def get_orders(self) -> list[dict]:
        with self.lock:
            with self._connect() as connection:
                rows = connection.execute("SELECT * FROM ordenes ORDER BY num_orden DESC").fetchall()
        return [dict(row) for row in rows]

    def get_order(self, num_orden: int) -> dict:
        with self.lock:
            with self._connect() as connection:
                row = connection.execute("SELECT * FROM ordenes WHERE num_orden = ?", (int(num_orden),)).fetchone()
        return dict(row) if row else {}

    def update_order(self, num_orden: int, comprador: str, items: dict[str, int], medio_pago: str, paga_con: float | None, vuelto: float | None, motivo: str) -> dict:
        if medio_pago not in ("Efectivo", "Transferencia"):
            raise ValueError("Seleccione un medio de pago")
        active = {p["clave"]: p for p in self.get_products(only_active=True)}
        clean_items = {clave: int(cantidad) for clave, cantidad in items.items() if clave in active and int(cantidad) > 0}
        if not clean_items:
            raise ValueError("La orden debe tener al menos un producto")
        total = round(sum(int(clean_items.get(p["clave"], 0)) * float(p["precio"]) for p in active.values()), 2)

        with self.lock:
            with self._connect() as connection:
                before_row = connection.execute("SELECT * FROM ordenes WHERE num_orden = ?", (int(num_orden),)).fetchone()
                if not before_row:
                    raise ValueError("La orden no existe")
                before = dict(before_row)
                import datetime
                modified = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                connection.execute("""
                    UPDATE ordenes
                    SET comprador = ?, items_json = ?, total = ?, medio_pago = ?, paga_con = ?, vuelto = ?,
                        sincronizado = 0, modificado_en = ?, motivo_modificacion = ?, estado = 'activa'
                    WHERE num_orden = ?
                """, (comprador.strip(), json.dumps(clean_items, ensure_ascii=False), total, medio_pago, paga_con, vuelto,
                      modified, motivo.strip(), int(num_orden)))
                after_row = connection.execute("SELECT * FROM ordenes WHERE num_orden = ?", (int(num_orden),)).fetchone()
                after = dict(after_row)
                connection.execute("""
                    INSERT INTO orden_modificaciones(num_orden, fecha_hora, accion, motivo, antes_json, despues_json)
                    VALUES (?, ?, 'editar', ?, ?, ?)
                """, (int(num_orden), modified, motivo.strip(), json.dumps(before, ensure_ascii=False), json.dumps(after, ensure_ascii=False)))
        return after

    def annul_order(self, num_orden: int, motivo: str) -> dict:
        with self.lock:
            with self._connect() as connection:
                before_row = connection.execute("SELECT * FROM ordenes WHERE num_orden = ?", (int(num_orden),)).fetchone()
                if not before_row:
                    raise ValueError("La orden no existe")
                before = dict(before_row)
                import datetime
                modified = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                connection.execute("""
                    UPDATE ordenes
                    SET estado = 'anulada', sincronizado = 0, modificado_en = ?, motivo_modificacion = ?
                    WHERE num_orden = ?
                """, (modified, motivo.strip(), int(num_orden)))
                after = dict(connection.execute("SELECT * FROM ordenes WHERE num_orden = ?", (int(num_orden),)).fetchone())
                connection.execute("""
                    INSERT INTO orden_modificaciones(num_orden, fecha_hora, accion, motivo, antes_json, despues_json)
                    VALUES (?, ?, 'anular', ?, ?, ?)
                """, (int(num_orden), modified, motivo.strip(), json.dumps(before, ensure_ascii=False), json.dumps(after, ensure_ascii=False)))
        return after
