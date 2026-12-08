import tempfile
import unittest
from pathlib import Path

from database import Database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.base = Path(self.tempdir.name)
        self.db = Database(self.base)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_migracion_y_tipo_productos(self):
        producto = self.db.upsert_product("Chori", 3500, 160, tipo="Comida")
        self.assertEqual(producto["tipo"], "Comida")
        self.assertEqual(producto["clave"], "chori")

    def test_guardar_venta_actualiza_stock_y_pendientes(self):
        self.db.upsert_product("Chori", 3500, 160, tipo="Comida")
        order = self.db.save_order("Mesa 1", {"chori": 2}, "Efectivo", 8000, 1000)

        self.assertEqual(order["total"], 7000.0)
        self.assertEqual(order["vuelto"], 1000.0)
        self.assertEqual(self.db.sold_quantity("chori"), 2)
        self.assertEqual(self.db.pending_count(), 1)
        self.assertEqual(self.db.next_order_number(), 2)

    def test_resumen_calcula_efectivo_total_y_vueltos(self):
        self.db.upsert_product("Chori", 3500, 160, tipo="Comida")
        self.db.save_order("", {"chori": 1}, "Efectivo", 4000, 500)
        self.db.save_order("", {"chori": 1}, "Transferencia", None, None)

        summary = self.db.summary(cambio_inicial=500)
        self.assertEqual(summary["efectivo"], 3500)
        self.assertEqual(summary["transferencia"], 3500)
        self.assertEqual(summary["total"], 7000)
        self.assertEqual(summary["efectivo_esperado"], 4000)
        self.assertEqual(summary["vueltos"], 500)

    def test_importar_csv_backup_y_exportacion(self):
        self.db.replace_products([
            {"nombre": "Chori", "tipo": "Comida", "precio": 3500, "stock_inicial": 160},
            {"nombre": "Gaseosa A", "tipo": "Bebida", "precio": 2500, "stock_inicial": 80},
        ])

        productos = self.db.get_products()
        self.assertEqual(len(productos), 2)
        self.assertEqual(self.db.get_product_by_key("gaseosa_a")["tipo"], "Bebida")

        destination = self.base / "historico.csv"
        self.db.save_order("Mesa", {"chori": 1}, "Transferencia", None, None)
        count = self.db.export_history(destination)
        self.assertEqual(count, 1)
        self.assertTrue(destination.exists())

    def test_editar_y_anular_orden(self):
        self.db.upsert_product("Chori", 3500, 160, tipo="Comida")
        self.db.upsert_product("Gaseosa", 2500, 80, tipo="Bebida")
        order = self.db.save_order("Mesa 1", {"chori": 2}, "Efectivo", 8000, 1000)

        edited = self.db.update_order(order["num_orden"], "Mesa 2", {"gaseosa": 3}, "Transferencia", None, None, "Corrección de carga")
        self.assertEqual(edited["total"], 7500)
        self.assertEqual(self.db.sold_quantity("chori"), 0)
        self.assertEqual(self.db.sold_quantity("gaseosa"), 3)

        summary = self.db.summary(cambio_inicial=500)
        self.assertEqual(summary["transferencia"], 7500)

        annulled = self.db.annul_order(order["num_orden"], "Venta no realizada")
        self.assertEqual(annulled["estado"], "anulada")
        summary = self.db.summary(cambio_inicial=500)
        self.assertEqual(summary["total"], 0)
        self.assertEqual(self.db.sold_quantity("gaseosa"), 0)

    def test_orden_sin_pago_descuenta_stock_sin_sumar_ingresos(self):
        self.db.upsert_product("Chori", 3500, 160, tipo="Comida")

        with self.assertRaises(ValueError):
            self.db.save_order("", {"chori": 2}, "Sin pago", None, None)

        order = self.db.save_order("Artista Invitado", {"chori": 2}, "Sin pago", None, None)
        summary = self.db.summary(cambio_inicial=500)

        self.assertEqual(order["total"], 7000)
        self.assertEqual(summary["sin_pago"], 7000)
        self.assertEqual(summary["efectivo"], 0)
        self.assertEqual(summary["transferencia"], 0)
        self.assertEqual(summary["total"], 0)
        self.assertEqual(self.db.sold_quantity("chori"), 2)


if __name__ == "__main__":
    unittest.main()
