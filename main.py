from __future__ import annotations

import csv
import json
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from PIL import Image

import customtkinter as ctk

from database import Database
from sync import SyncService


BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"


class CajaApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("green")
        self.title("Caja Buffet — Peña Scout 754")
        self.geometry("1180x760")
        self.minsize(900, 620)
        self.configure(fg_color="#F4F1EA")

        self.database = Database(BASE_DIR)
        self.config = self._load_config()
        self.edit_unlocked = False
        self.product_controls: dict[str, dict] = {}
        self.manage_rows: list[dict] = []

        self.sync_service = SyncService(
            self.database,
            lambda key: self.config.get(key),
            on_status=self._status_from_thread,
        )

        self.stock_widths = (240, 120, 130, 100, 150)

        self._build_ui()
        self._refresh_all()
        self._set_admin_controls(False)
        pending = self.database.pending_count()
        self._status_from_thread(pending == 0, pending, "Estado inicial")
        self.sync_service.start()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _load_config(self) -> dict:
        if not CONFIG_PATH.exists():
            example_path = BASE_DIR / "config.example.json"
            if example_path.exists():
                CONFIG_PATH.write_text(example_path.read_text(encoding="utf-8"), encoding="utf-8")
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, FileNotFoundError):
            data = {}
        tipos = data.get("tipos", ["Comida", "Bebida", "Mesa Dulce"])
        if not isinstance(tipos, list):
            tipos = ["Comida", "Bebida", "Mesa Dulce"]
        return {
            "webhook_url": data.get("webhook_url", ""),
            "api_key": str(data.get("api_key", "")),
            "pin_admin": str(data.get("pin_admin", "1234")),
            "cambio_inicial": float(data.get("cambio_inicial", 0) or 0),
            "tipos": [str(tipo).strip() for tipo in tipos if str(tipo).strip()],
            "usar_checkboxes": bool(data.get("usar_checkboxes", True)),
            "sync_enabled": bool(data.get("sync_enabled", True)),
            "sync_mode": str(data.get("sync_mode", "cada_tiempo")),
            "sync_interval_minutes": max(1, int(data.get("sync_interval_minutes", 15))),
            "sync_every_orders": max(1, int(data.get("sync_every_orders", 10))),
        }

    def _save_config(self) -> None:
        CONFIG_PATH.write_text(json.dumps(self.config, ensure_ascii=False, indent=2), encoding="utf-8")

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="#1B5E3B", corner_radius=0, height=82)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        logo_path = BASE_DIR / "imagenes" / "LOGO COLOR.png"
        if logo_path.exists():
            image = ctk.CTkImage(light_image=Image.open(logo_path), dark_image=Image.open(logo_path), size=(58, 58))
            ctk.CTkLabel(header, text="", image=image).grid(row=0, column=0, rowspan=2, padx=14, pady=10)

        ctk.CTkLabel(header, text="CAJA BUFFET", text_color="white", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=1, sticky="sw", pady=(10, 0))
        ctk.CTkLabel(header, text="Peña Scout 754", text_color="#D8E8DE", font=ctk.CTkFont(size=14)).grid(row=1, column=1, sticky="nw")

        self.status_label = ctk.CTkLabel(header, text="Estado: revisando…", text_color="white", font=ctk.CTkFont(size=13, weight="bold"))
        self.status_label.grid(row=0, column=2, padx=14, sticky="s")
        self.order_notice = ctk.CTkLabel(header, text="", text_color="#D8E8DE", font=ctk.CTkFont(size=12, weight="bold"))
        self.order_notice.grid(row=1, column=2, padx=14, pady=(2, 8), sticky="n")

        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)
        self.tabview.add("Caja")
        self.tabview.add("Resumen")
        self.tabview.add("Órdenes")
        self.tabview.add("Precios y Productos")

        self._build_caja()
        self._build_resumen()
        self._build_orders()
        self._build_products()

    def _build_caja(self) -> None:
        tab = self.tabview.tab("Caja")
        tab.grid_columnconfigure(0, weight=3)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(tab)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        top.grid_columnconfigure(1, weight=1)

        self.order_label = ctk.CTkLabel(top, text="Orden N.º 1", font=ctk.CTkFont(size=24, weight="bold"), text_color="#1B5E3B")
        self.order_label.grid(row=0, column=0, padx=12, pady=8)
        ctk.CTkLabel(top, text="Comprador / Mesa:").grid(row=0, column=1, sticky="e", padx=(0, 6))
        self.buyer_entry = ctk.CTkEntry(top, width=220)
        self.buyer_entry.grid(row=0, column=2, padx=(0, 12), pady=8)

        self.product_scroll = ctk.CTkScrollableFrame(tab, label_text="Productos")
        self.product_scroll.grid(row=1, column=0, sticky="nsew", padx=(0, 8))

        pay = ctk.CTkFrame(tab)
        pay.grid(row=1, column=1, sticky="nsew")
        pay.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(pay, text="TOTAL", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(14, 0))
        self.total_label = ctk.CTkLabel(pay, text="$ 0", font=ctk.CTkFont(size=34, weight="bold"), text_color="#1B5E3B")
        self.total_label.pack(pady=(0, 14))

        ctk.CTkLabel(pay, text="Medio de Pago").pack(anchor="w", padx=12)
        self.payment_combo = ctk.CTkComboBox(pay, values=["", "Efectivo", "Transferencia", "Sin pago"], state="readonly", command=lambda _: self._payment_changed())
        self.payment_combo.set("")
        self.payment_combo.pack(fill="x", padx=12, pady=(4, 12))
        self._bind_payment_text_click(self.payment_combo)

        ctk.CTkLabel(pay, text="Paga con").pack(anchor="w", padx=12)
        self.pays_entry = ctk.CTkEntry(pay, state="disabled")
        self.pays_entry.pack(fill="x", padx=12, pady=(4, 12))
        self.pays_entry.bind("<KeyRelease>", lambda _: self._update_total())
        self.pays_entry.bind("<Tab>", lambda _event: (self.save_button.focus_set(), "break")[-1])

        ctk.CTkLabel(pay, text="Vuelto").pack(anchor="w", padx=12)
        self.change_label = ctk.CTkLabel(pay, text="$ 0", font=ctk.CTkFont(size=22, weight="bold"))
        self.change_label.pack(pady=(4, 12))

        self.save_button = ctk.CTkButton(pay, text="GUARDAR ORDEN", height=48, command=self._save_order)
        self.save_button.pack(fill="x", padx=12, pady=12)
        self.save_button.bind("<Return>", lambda _event: self._save_order())
        self.save_button.bind("<KP_Enter>", lambda _event: self._save_order())
        self.bind("<Control-Return>", lambda _: self._save_order())

        self.sync_button = ctk.CTkButton(pay, text="Sincronizar ahora", height=36, command=self._sync_manual)
        self.sync_button.pack(fill="x", padx=12, pady=(0, 12))

    def _build_resumen(self) -> None:
        tab = self.tabview.tab("Resumen")
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=0)
        tab.grid_rowconfigure(2, weight=1)

        cards = ctk.CTkFrame(tab)
        cards.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        for index in range(6):
            cards.grid_columnconfigure(index, weight=1)

        self.summary_labels: dict[str, ctk.CTkLabel] = {}
        items = [("efectivo", "Efectivo"), ("transferencia", "Transferencia"), ("sin_pago", "Consumo Sin Pago / Artistas"), ("total", "Total General"), ("esperado", "Caja Física Esperada"), ("vueltos", "Vueltos Entregados")]
        for index, (key, title) in enumerate(items):
            frame = ctk.CTkFrame(cards)
            frame.grid(row=0, column=index, padx=5, pady=8, sticky="nsew")
            ctk.CTkLabel(frame, text=title, text_color="#5C5C5C").pack(pady=(8, 2))
            label = ctk.CTkLabel(frame, text="$ 0", font=ctk.CTkFont(size=18, weight="bold"), text_color="#1B5E3B")
            label.pack(pady=(2, 8))
            self.summary_labels[key] = label

        self.stock_header = ctk.CTkFrame(tab, fg_color="#D8E8DE")
        self.stock_header.grid(row=1, column=0, sticky="ew")
        stock_titles = ("Producto", "Precio", "Stock Inicial", "Vendidos", "Stock Restante")
        for column, (title, width) in enumerate(zip(stock_titles, self.stock_widths)):
            self.stock_header.grid_columnconfigure(column, weight=0, minsize=width)
            ctk.CTkLabel(self.stock_header, text=title, font=ctk.CTkFont(weight="bold"), text_color="#1B5E3B").grid(row=0, column=column, padx=8, pady=7, sticky="w")

        self.stock_scroll = ctk.CTkScrollableFrame(tab, label_text="")
        self.stock_scroll.grid(row=2, column=0, sticky="nsew")

    def _build_orders(self) -> None:
        tab = self.tabview.tab("Órdenes")
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)
        self.orders_unlocked = False

        lock = ctk.CTkFrame(tab)
        lock.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.orders_lock_status = ctk.CTkLabel(lock, text="🔒 Órdenes protegidas", font=ctk.CTkFont(size=16, weight="bold"), text_color="#9A4D00")
        self.orders_lock_status.pack(side="left", padx=12, pady=8)
        self.orders_unlock_button = ctk.CTkButton(lock, text="🔓 Desbloquear Órdenes", command=self._unlock_orders)
        self.orders_unlock_button.pack(side="right", padx=12, pady=8)

        header = ctk.CTkFrame(tab, fg_color="#D8E8DE")
        header.grid(row=1, column=0, sticky="ew")
        titles = ("Orden", "Fecha", "Comprador", "Total", "Pago", "Estado", "Acciones")
        widths = (70, 150, 180, 100, 120, 100, 180)
        for column, (title, width) in enumerate(zip(titles, widths)):
            header.grid_columnconfigure(column, weight=0, minsize=width)
            ctk.CTkLabel(header, text=title, font=ctk.CTkFont(weight="bold"), text_color="#1B5E3B").grid(row=0, column=column, padx=6, pady=7, sticky="w")

        self.orders_scroll = ctk.CTkScrollableFrame(tab, label_text="")
        self.orders_scroll.grid(row=2, column=0, sticky="nsew")

    def _unlock_orders(self) -> None:
        dialog = ctk.CTkInputDialog(text="Ingrese el PIN de administrador", title="Desbloquear Órdenes")
        entered = dialog.get_input()
        if entered is not None:
            if entered == str(self.config["pin_admin"]):
                self.orders_unlocked = True
                self.orders_lock_status.configure(text="🔓 Órdenes desbloqueadas", text_color="#1B5E3B")
                self.orders_unlock_button.configure(state="disabled")
                self._refresh_orders()
            else:
                messagebox.showerror("PIN incorrecto", "El PIN ingresado no es válido.")

    def _build_products(self) -> None:
        tab = self.tabview.tab("Precios y Productos")
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=0)

        self.lock_frame = ctk.CTkFrame(tab)
        self.lock_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.lock_status = ctk.CTkLabel(self.lock_frame, text="🔒 Edición bloqueada", font=ctk.CTkFont(size=16, weight="bold"), text_color="#9A4D00")
        self.lock_status.pack(side="left", padx=12, pady=10)
        self.unlock_button = ctk.CTkButton(self.lock_frame, text="🔓 Desbloquear para Editar", command=self._unlock_editing)
        self.unlock_button.pack(side="right", padx=12, pady=8)
        self.lock_button = ctk.CTkButton(self.lock_frame, text="🔒 Guardar y Bloquear", command=self._lock_editing, fg_color="#1B5E3B")

        self.admin_frame = ctk.CTkFrame(tab)
        self.admin_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))

        for column in range(10):
            self.admin_frame.grid_columnconfigure(column, weight=1)
        ctk.CTkLabel(self.admin_frame, text="Nombre").grid(row=0, column=0, padx=5)
        ctk.CTkLabel(self.admin_frame, text="Precio").grid(row=0, column=1, padx=5)
        ctk.CTkLabel(self.admin_frame, text="Stock Inicial").grid(row=0, column=2, padx=5)
        ctk.CTkLabel(self.admin_frame, text="Tipo").grid(row=0, column=3, padx=5)
        self.new_name = ctk.CTkEntry(self.admin_frame, width=164)
        self.new_price = ctk.CTkEntry(self.admin_frame)
        self.new_stock = ctk.CTkEntry(self.admin_frame)
        self.new_type = ctk.CTkComboBox(self.admin_frame, values=self.config["tipos"], state="readonly")
        self.new_type.set(self.config["tipos"][0] if self.config["tipos"] else "Comida")
        self.new_name.grid(row=1, column=0, padx=5, pady=8, sticky="ew")
        self.new_price.grid(row=1, column=1, padx=5, pady=8, sticky="ew")
        self.new_stock.grid(row=1, column=2, padx=5, pady=8, sticky="ew")
        self.new_type.grid(row=1, column=3, padx=5, pady=8, sticky="ew")
        self.add_button = ctk.CTkButton(self.admin_frame, text="Agregar Producto", command=self._add_product)
        self.add_button.grid(row=1, column=4, padx=5, pady=8, sticky="ew")
        self.import_button = ctk.CTkButton(self.admin_frame, text="📂 Importar CSV", command=self._import_csv)
        self.import_button.grid(row=1, column=5, padx=5, pady=8, sticky="ew")
        self.fetch_button = ctk.CTkButton(self.admin_frame, text="☁️ Traer desde Sheets", command=self._fetch_from_sheets)
        self.fetch_button.grid(row=1, column=6, padx=5, pady=8, sticky="ew")
        self.export_button = ctk.CTkButton(self.admin_frame, text="💾 Exportar Historial", command=self._export_history)
        self.export_button.grid(row=1, column=7, padx=5, pady=8, sticky="ew")

        ctk.CTkLabel(self.admin_frame, text="Tipos configurables (separados por coma)").grid(row=2, column=0, columnspan=2, padx=5, sticky="w")
        self.types_entry = ctk.CTkEntry(self.admin_frame)
        self.types_entry.insert(0, ", ".join(self.config["tipos"]))
        self.types_entry.grid(row=3, column=0, columnspan=2, padx=5, pady=8, sticky="ew")
        self.checkbox_switch = ctk.CTkSwitch(self.admin_frame, text="Usar checkboxes en Caja")
        if self.config["usar_checkboxes"]:
            self.checkbox_switch.select()
        else:
            self.checkbox_switch.deselect()
        self.checkbox_switch.grid(row=3, column=2, padx=5, pady=8, sticky="w")

        ctk.CTkLabel(self.admin_frame, text="Cambio inicial").grid(row=4, column=0, padx=5)
        ctk.CTkLabel(self.admin_frame, text="URL del Webhook").grid(row=4, column=1, columnspan=2, padx=5)
        ctk.CTkLabel(self.admin_frame, text="Nuevo PIN").grid(row=4, column=3, padx=5)
        ctk.CTkLabel(self.admin_frame, text="Clave API").grid(row=4, column=4, padx=5)
        self.change_entry = ctk.CTkEntry(self.admin_frame)
        self.webhook_entry = ctk.CTkEntry(self.admin_frame)
        self.pin_entry = ctk.CTkEntry(self.admin_frame, show="*")
        self.api_key_entry = ctk.CTkEntry(self.admin_frame, show="*")
        self.change_entry.insert(0, str(self.config["cambio_inicial"]))
        self.webhook_entry.insert(0, str(self.config["webhook_url"]))
        self.pin_entry.insert(0, str(self.config["pin_admin"]))
        self.api_key_entry.insert(0, str(self.config["api_key"]))
        self.change_entry.grid(row=5, column=0, padx=5, pady=8, sticky="ew")
        self.webhook_entry.grid(row=5, column=1, columnspan=2, padx=5, pady=8, sticky="ew")
        self.pin_entry.grid(row=5, column=3, padx=5, pady=8, sticky="ew")
        self.api_key_entry.grid(row=5, column=4, padx=5, pady=8, sticky="ew")

        ctk.CTkLabel(self.admin_frame, text="Sincronización").grid(row=2, column=4, padx=5, sticky="w")
        self.sync_switch = ctk.CTkSwitch(self.admin_frame, text="Habilitar")
        if self.config["sync_enabled"]:
            self.sync_switch.select()
        else:
            self.sync_switch.deselect()
        self.sync_switch.grid(row=3, column=4, padx=5, pady=8, sticky="w")

        ctk.CTkLabel(self.admin_frame, text="Modo").grid(row=2, column=5, padx=5, sticky="w")
        self.sync_mode = ctk.CTkComboBox(self.admin_frame, values=["cada_orden", "cada_tiempo", "cada_ordenes", "manual"], state="readonly", width=150)
        self.sync_mode.set(self.config["sync_mode"])
        self.sync_mode.grid(row=3, column=5, padx=5, pady=8, sticky="ew")

        ctk.CTkLabel(self.admin_frame, text="Minutos").grid(row=2, column=6, padx=5, sticky="w")
        self.sync_minutes = ctk.CTkEntry(self.admin_frame, width=70)
        self.sync_minutes.insert(0, str(self.config["sync_interval_minutes"]))
        self.sync_minutes.grid(row=3, column=6, padx=5, pady=8, sticky="w")

        ctk.CTkLabel(self.admin_frame, text="Órdenes").grid(row=2, column=7, padx=5, sticky="w")
        self.sync_orders = ctk.CTkEntry(self.admin_frame, width=70)
        self.sync_orders.insert(0, str(self.config["sync_every_orders"]))
        self.sync_orders.grid(row=3, column=7, padx=5, pady=8, sticky="w")

        self.manage_header = ctk.CTkFrame(tab, fg_color="#D8E8DE")
        self.manage_header.grid(row=6, column=0, sticky="ew")
        self.manage_header.grid_columnconfigure(0, weight=0, minsize=180)
        self.manage_header.grid_columnconfigure(1, weight=0, minsize=130)
        self.manage_header.grid_columnconfigure(2, weight=0, minsize=100)
        self.manage_header.grid_columnconfigure(3, weight=0, minsize=100)
        self.manage_header.grid_columnconfigure(4, weight=0, minsize=100)
        for column, title in enumerate(("Nombre", "Tipo", "Precio", "Stock inicial", "Activo")):
            ctk.CTkLabel(self.manage_header, text=title, font=ctk.CTkFont(weight="bold"), text_color="#1B5E3B").grid(row=0, column=column, padx=8, pady=7, sticky="w")

        self.manage_scroll = ctk.CTkScrollableFrame(tab, label_text="")
        self.manage_scroll.grid(row=7, column=0, sticky="nsew")

        tab.grid_rowconfigure(7, weight=1)

        self._set_admin_controls(False)

    def _refresh_all(self) -> None:
        self.order_label.configure(text=f"Orden N.º {self.database.next_order_number()}")
        self._refresh_caja()
        self._refresh_summary()
        self._refresh_orders()
        self._refresh_manage_table()

    def _refresh_caja(self) -> None:
        for widget in self.product_scroll.winfo_children():
            widget.destroy()
        self.product_controls.clear()

        productos = self.database.get_products(only_active=True)
        sold = self.database.sold_quantities()

        tipos_configurados = list(self.config["tipos"])
        rank = {tipo.lower(): index for index, tipo in enumerate(tipos_configurados)}
        productos.sort(key=lambda p: (rank.get(str(p.get("tipo", "Comida")).lower(), len(rank)), str(p.get("nombre", "")).lower()))

        row_index = 0
        tipo_actual = None
        for product in productos:
            tipo = str(product.get("tipo") or "Comida")
            if tipo != tipo_actual:
                tipo_actual = tipo
                header = ctk.CTkFrame(self.product_scroll, fg_color="#D8E8DE")
                header.grid(row=row_index, column=0, sticky="ew", padx=4, pady=(8, 3))
                ctk.CTkLabel(header, text=tipo.upper(), text_color="#1B5E3B", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=10, pady=5)
                row_index += 1

            row = ctk.CTkFrame(self.product_scroll)
            row.grid(row=row_index, column=0, sticky="ew", pady=3, padx=4)
            row.grid_columnconfigure(1, weight=1)
            row_index += 1

            quantities = tk.IntVar(value=0)
            checkbox = ctk.CTkCheckBox(row, text="", width=24)
            if self.config["usar_checkboxes"]:
                checkbox.grid(row=0, column=0, padx=(8, 4))

            vendidos = sold.get(product["clave"], 0)
            restante = int(product["stock_inicial"] - vendidos)
            ctk.CTkLabel(row, text=product["nombre"], font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=1, sticky="w")
            ctk.CTkLabel(row, text=f"${float(product['precio']):,.0f}  |  Stock: {restante}", text_color="#5C5C5C").grid(row=0, column=2, padx=8)

            minus = ctk.CTkButton(row, text="-", width=34, height=30)
            quantity_entry = ctk.CTkEntry(row, width=48, justify="center")
            quantity_entry.insert(0, "0")
            plus = ctk.CTkButton(row, text="+", width=34, height=30)
            minus.grid(row=0, column=3, padx=2)
            quantity_entry.grid(row=0, column=4, padx=2)
            plus.grid(row=0, column=5, padx=(2, 8))

            def checkbox_changed(var=quantities, box=checkbox, qty=quantity_entry):
                if box.get():
                    if var.get() == 0:
                        var.set(1)
                        qty.delete(0, "end")
                        qty.insert(0, "1")
                else:
                    var.set(0)
                    qty.delete(0, "end")
                    qty.insert(0, "0")
                self._update_total()

            checkbox.configure(command=checkbox_changed)

            minus.configure(command=lambda var=quantities, box=checkbox, qty=quantity_entry: self._change_quantity(-1, var, box, qty))
            plus.configure(command=lambda var=quantities, box=checkbox, qty=quantity_entry: self._change_quantity(1, var, box, qty))
            quantity_entry.bind("<KeyRelease>", lambda _event, box=checkbox, qty=quantity_entry, var=quantities: self._quantity_typed(box, qty, var))

            self.product_controls[product["clave"]] = {
                "product": product,
                "checkbox": checkbox,
                "quantity": quantity_entry,
                "variable": quantities,
            }
        self._update_total()

    def _change_quantity(self, delta: int, var: tk.IntVar, box: ctk.CTkCheckBox, qty: ctk.CTkEntry) -> None:
        try:
            value = int(qty.get() or 0)
        except ValueError:
            value = var.get()
        value = max(0, value + delta)
        var.set(value)
        qty.delete(0, "end")
        qty.insert(0, str(value))
        if self.config["usar_checkboxes"]:
            box.select() if value > 0 else box.deselect()
        self._update_total()

    def _quantity_typed(self, checkbox: ctk.CTkCheckBox, entry: ctk.CTkEntry, variable: tk.IntVar) -> None:
        try:
            value = max(0, int(entry.get() or 0))
        except ValueError:
            value = 0
        variable.set(value)
        if value > 0:
            checkbox.select()
        else:
            checkbox.deselect()
        self._update_total()

    def _payment_changed(self) -> None:
        cash = self.payment_combo.get() == "Efectivo"
        self.pays_entry.configure(state="normal" if cash else "disabled")
        if not cash:
            self.pays_entry.delete(0, "end")
        self._update_total()

    def _update_total(self) -> None:
        total = 0.0
        for item in self.product_controls.values():
            try:
                quantity = int(item["quantity"].get() or 0)
            except ValueError:
                quantity = 0
            if quantity <= 0:
                continue
            if self.config["usar_checkboxes"] and not item["checkbox"].get():
                continue
            total += quantity * float(item["product"]["precio"])
        self.total_label.configure(text=f"$ {total:,.0f}")

        if self.payment_combo.get() == "Efectivo":
            try:
                paid = float(self.pays_entry.get() or 0)
            except ValueError:
                paid = 0
            change = paid - total
            self.change_label.configure(text=f"$ {change:,.0f}", text_color=("#C0392B" if change < 0 else "#1B5E3B"))
        else:
            self.change_label.configure(text="$ 0", text_color="#1B5E3B")

    def _save_order(self) -> None:
        items = {}
        for clave, item in self.product_controls.items():
            try:
                quantity = int(item["quantity"].get() or 0)
            except ValueError:
                quantity = 0
            if quantity > 0:
                if not self.config["usar_checkboxes"] or item["checkbox"].get():
                    items[clave] = quantity

        payment = self.payment_combo.get()
        if not items:
            messagebox.showwarning("Orden incompleta", "Seleccione al menos un producto.")
            return
        if payment not in ("Efectivo", "Transferencia", "Sin pago"):
            messagebox.showwarning("Orden incompleta", "Seleccione el medio de pago.")
            return
        if payment == "Sin pago" and not self.buyer_entry.get().strip():
            messagebox.showwarning("Comprador obligatorio", "Para una orden Sin pago debe completar Comprador / Mesa.")
            return

        total = sum(int(item["quantity"].get() or 0) * float(item["product"]["precio"])
                    for item in self.product_controls.values()
                    if int(item["quantity"].get() or 0) > 0
                    and (not self.config["usar_checkboxes"] or item["checkbox"].get()))
        paid = None
        change = None
        if payment == "Efectivo":
            try:
                paid = float(self.pays_entry.get() or 0)
            except ValueError:
                paid = 0
            if paid < total:
                messagebox.showwarning("Monto insuficiente", "El monto recibido debe ser igual o mayor al total.")
                return
            change = round(paid - total, 2)

        try:
            order = self.database.save_order(self.buyer_entry.get(), items, payment, paid, change)
        except Exception as exc:
            self.order_notice.configure(text="✕ No se pudo guardar la orden", text_color="#FFCACA")
            messagebox.showerror("Error al guardar", str(exc))
            return

        self.buyer_entry.delete(0, "end")
        self.payment_combo.set("")
        self.pays_entry.delete(0, "end")
        self.pays_entry.configure(state="disabled")
        self.order_label.configure(text=f"Orden N.º {self.database.next_order_number()}")
        self._refresh_caja()
        self._refresh_summary()
        if self.config["sync_enabled"] and self.config["sync_mode"] == "cada_orden":
            threading.Thread(target=self.sync_service.sync_now, name="sync-save-order", daemon=True).start()
        self.order_notice.configure(text=f"✓ Orden N.º {order['num_orden']} guardada correctamente", text_color="#D6F6D9")
        self.after(8000, lambda: self.order_notice.configure(text="", text_color="#D8E8DE"))

    def _refresh_summary(self) -> None:
        data = self.database.summary(float(self.config["cambio_inicial"]))
        self.summary_labels["efectivo"].configure(text=f"$ {data['efectivo']:,.0f}")
        self.summary_labels["transferencia"].configure(text=f"$ {data['transferencia']:,.0f}")
        self.summary_labels["total"].configure(text=f"$ {data['total']:,.0f}")
        self.summary_labels["esperado"].configure(text=f"$ {data['efectivo_esperado']:,.0f}")
        self.summary_labels["vueltos"].configure(text=f"$ {data['vueltos']:,.0f}")
        self.summary_labels["sin_pago"].configure(text=f"$ {data['sin_pago']:,.0f}")

        for widget in self.stock_scroll.winfo_children():
            widget.destroy()

        for row_number, product in enumerate(data["stock"], start=0):
            bg = "#FFFFFF"
            text_color = "#1A1A1A"
            if product["restante"] <= 0:
                bg = "#F8CACA"
            elif product["restante"] <= 10:
                bg = "#FFF0A6"
            row = ctk.CTkFrame(self.stock_scroll, fg_color=bg)
            row.grid(row=row_number, column=0, sticky="ew", pady=1)
            for column, width in enumerate(self.stock_widths):
                row.grid_columnconfigure(column, weight=0, minsize=width)
            values = (product["nombre"], f"$ {product['precio']:,.0f}", str(product["stock_inicial"]), str(product["vendidos"]), str(product["restante"]))
            for column, value in enumerate(values):
                ctk.CTkLabel(row, text=value, text_color=text_color).grid(row=0, column=column, padx=8, pady=6, sticky="w")

    def _set_admin_controls(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for widget in (self.new_name, self.new_price, self.new_stock, self.new_type, self.types_entry, self.checkbox_switch,
                       self.sync_switch, self.sync_mode, self.sync_minutes, self.sync_orders,
                       self.change_entry, self.webhook_entry, self.pin_entry, self.api_key_entry,
                       self.add_button, self.import_button, self.fetch_button, self.export_button):
            widget.configure(state=state)

        for row in self.manage_rows:
            for widget in row["widgets"]:
                widget.configure(state=state)

        if enabled:
            self.lock_status.configure(text="🔓 Edición desbloqueada", text_color="#1B5E3B")
            self.unlock_button.pack_forget()
            self.lock_button.pack(side="right", padx=12, pady=8)
        else:
            self.lock_status.configure(text="🔒 Edición bloqueada", text_color="#9A4D00")
            self.lock_button.pack_forget()
            self.unlock_button.pack(side="right", padx=12, pady=8)

    def _unlock_editing(self) -> None:
        dialog = ctk.CTkInputDialog(text="Ingrese el PIN de administrador", title="Desbloquear edición")
        entered = dialog.get_input()
        if entered is not None:
            if entered == str(self.config["pin_admin"]):
                self.edit_unlocked = True
                self._set_admin_controls(True)
            else:
                messagebox.showerror("PIN incorrecto", "El PIN ingresado no es válido.")

    def _lock_editing(self) -> None:
        try:
            cambio = float(self.change_entry.get() or 0)
            if cambio < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Configuración inválida", "El cambio inicial debe ser un número válido.")
            return

        for row in self.manage_rows:
            try:
                nombre = row["name"].get().strip()
                precio = float(row["price"].get() or 0)
                stock = int(row["stock"].get() or 0)
                tipo = row["tipo"].get().strip() or "Comida"
            except (ValueError, tk.TclError):
                messagebox.showerror("Datos inválidos", "Revise precio y stock de los productos.")
                return
            if not nombre:
                continue
            self.database.update_product(row["id"], nombre, precio, stock, 1 if row["active"].get() else 0, tipo)

        new_pin = self.pin_entry.get().strip()
        if not new_pin:
            messagebox.showerror("PIN inválido", "El PIN no puede estar vacío.")
            return
        self.config["cambio_inicial"] = cambio
        self.config["webhook_url"] = self.webhook_entry.get().strip()
        self.config["api_key"] = self.api_key_entry.get().strip()
        self.config["pin_admin"] = new_pin
        tipos = [tipo.strip() for tipo in self.types_entry.get().split(",") if tipo.strip()]
        if not tipos:
            messagebox.showerror("Tipos inválidos", "Configure al menos un tipo de producto.")
            return
        self.config["tipos"] = tipos
        self.config["usar_checkboxes"] = self.checkbox_switch.get()
        self.config["sync_enabled"] = self.sync_switch.get()
        self.config["sync_mode"] = self.sync_mode.get()
        try:
            self.config["sync_interval_minutes"] = max(1, int(self.sync_minutes.get() or 0))
            self.config["sync_every_orders"] = max(1, int(self.sync_orders.get() or 0))
        except ValueError:
            pass
        self._save_config()
        self.edit_unlocked = False
        self._set_admin_controls(False)
        self._refresh_all()
        messagebox.showinfo("Configuración guardada", "Los cambios fueron guardados y la edición quedó bloqueada.")
        self.new_type.configure(values=self.config["tipos"])
        self.new_type.set(self.config["tipos"][0])

    def _refresh_manage_table(self) -> None:
        for widget in self.manage_scroll.winfo_children():
            widget.destroy()
        self.manage_rows.clear()

        for row_number, product in enumerate(self.database.get_products(), start=0):
            row = ctk.CTkFrame(self.manage_scroll)
            row.grid(row=row_number, column=0, sticky="ew", pady=2)
            row.grid_columnconfigure(0, weight=0, minsize=180)
            row.grid_columnconfigure(1, weight=0, minsize=130)
            row.grid_columnconfigure(2, weight=0, minsize=100)
            row.grid_columnconfigure(3, weight=0, minsize=100)
            row.grid_columnconfigure(4, weight=0, minsize=100)

            name = ctk.CTkEntry(row, width=164)
            name.insert(0, product["nombre"])
            price = ctk.CTkEntry(row, width=100)
            price.insert(0, str(int(product["precio"] if float(product["precio"]).is_integer() else product["precio"])))
            stock = ctk.CTkEntry(row, width=100)
            stock.insert(0, str(product["stock_inicial"]))
            active = ctk.BooleanVar(value=bool(product["activo"]))
            checkbox = ctk.CTkCheckBox(row, text="Visible", variable=active)
            tipo_valor = str(product.get("tipo") or self.config["tipos"][0])
            tipos_fila = list(self.config["tipos"])
            if tipo_valor not in tipos_fila:
                tipos_fila.append(tipo_valor)
            tipo = ctk.CTkComboBox(row, values=tipos_fila, width=130, state="readonly")
            tipo.set(tipo_valor)

            name.grid(row=0, column=0, padx=8, pady=5, sticky="w")
            tipo.grid(row=0, column=1, padx=8, pady=5)
            price.grid(row=0, column=2, padx=8, pady=5)
            stock.grid(row=0, column=3, padx=8, pady=5)
            checkbox.grid(row=0, column=4, padx=8, pady=5)

            widgets = [name, tipo, price, stock, checkbox]
            if self.edit_unlocked:
                state = "normal"
            else:
                state = "disabled"
            for widget in widgets:
                widget.configure(state=state)

            self.manage_rows.append({"id": product["id"], "name": name, "tipo": tipo, "price": price, "stock": stock, "active": active, "widgets": widgets})

    def _add_product(self) -> None:
        try:
            nombre = self.new_name.get().strip()
            precio = float(self.new_price.get() or 0)
            stock = int(self.new_stock.get() or 0)
            tipo = self.new_type.get().strip() or "Comida"
        except ValueError:
            messagebox.showerror("Datos inválidos", "Ingrese nombre, precio y stock válidos.")
            return
        if not nombre:
            messagebox.showerror("Datos inválidos", "Ingrese el nombre del producto.")
            return
        self.database.upsert_product(nombre, precio, stock, tipo)
        self.new_name.delete(0, "end")
        self.new_price.delete(0, "end")
        self.new_stock.delete(0, "end")
        self._refresh_manage_table()
        self._set_admin_controls(True)

    def _import_csv(self) -> None:
        path = filedialog.askopenfilename(title="Importar productos desde CSV", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as file:
                sample = file.read(4096)
                file.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=";,\t,")
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(file, dialect=dialect)
                products = []
                for row in reader:
                    normalized = {str(key).strip().lower(): value for key, value in row.items() if key is not None}
                    nombre = normalized.get("nombre") or normalized.get("name")
                    if not nombre:
                        continue
                    products.append({
                        "nombre": nombre.strip(),
                        "precio": float(str(normalized.get("precio") or normalized.get("price") or 0).replace(".", "").replace(",", ".")),
                        "stock_inicial": int(normalized.get("stock_inicial") or normalized.get("stock") or 0),
                        "tipo": str(normalized.get("tipo") or self.config["tipos"][0]).strip(),
                    })
        except (OSError, csv.Error, ValueError) as exc:
            messagebox.showerror("Error al importar", str(exc))
            return
        if not products:
            messagebox.showwarning("CSV vacío", "No se encontraron productos válidos.")
            return

        replace = messagebox.askyesno("Modo de importación", "¿Desea reemplazar completamente la lista actual?\nSeleccione No para agregar o actualizar productos existentes.")
        if replace:
            self.database.replace_products(products)
        else:
            for product in products:
                self.database.upsert_product(product["nombre"], product["precio"], product["stock_inicial"], tipo=product["tipo"])
        self._refresh_manage_table()
        self._set_admin_controls(True)
        messagebox.showinfo("Importación completa", f"Se procesaron {len(products)} productos.")

    def _fetch_from_sheets(self) -> None:
        def worker() -> None:
            try:
                products = self.sync_service.fetch_products()
                self.database.replace_products(products)
                self.after(0, lambda: (self._refresh_manage_table(), self._set_admin_controls(True), messagebox.showinfo("Catálogo actualizado", f"Se descargaron {len(products)} productos.")))
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror("Error de sincronización", str(exc)))
        threading.Thread(target=worker, name="fetch-products", daemon=True).start()

    def _export_history(self) -> None:
        destination = filedialog.asksaveasfilename(title="Exportar historial completo", defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not destination:
            return
        try:
            count = self.database.export_history(Path(destination))
        except OSError as exc:
            messagebox.showerror("Error al exportar", str(exc))
            return
        messagebox.showinfo("Exportación completa", f"Se exportaron {count} órdenes.")

    def _status_from_thread(self, online: bool, pending: int, message: str) -> None:
        def update() -> None:
            if not self.config["sync_enabled"]:
                pending = self.database.pending_count()
                self.status_label.configure(text=f"⏸ Sincronización deshabilitada / Pendientes: {pending}", text_color="#FFD66B")
            elif online:
                self.status_label.configure(text="🟢 Online - Todo sincronizado", text_color="white")
            else:
                self.status_label.configure(text=f"🟠 Offline / Pendientes: {pending}", text_color="#FFD66B")
        self.after(0, update)

    def _on_close(self) -> None:
        self.sync_service.stop()
        self.destroy()

    def _payment_tab(self, _event=None):
        if self.payment_combo.get() == "Efectivo":
            self.pays_entry.focus_set()
        else:
            self.save_button.focus_set()
        return "break"

    def _sync_manual(self) -> None:
        self.status_label.configure(text="Sincronizando…", text_color="white")
        threading.Thread(target=self.sync_service.sync_now, name="sync-manual", daemon=True).start()

    def _refresh_orders(self) -> None:
        for widget in self.orders_scroll.winfo_children():
            widget.destroy()

        for row_number, order in enumerate(self.database.get_orders(), start=0):
            row = ctk.CTkFrame(self.orders_scroll)
            row.grid(row=row_number, column=0, sticky="ew", pady=2)
            widths = (70, 150, 180, 100, 120, 100, 180)
            for column, width in enumerate(widths):
                row.grid_columnconfigure(column, weight=0, minsize=width)

            estado = str(order.get("estado") or "activa")
            fg = "#F8CACA" if estado == "anulada" else "#FFFFFF"
            row.configure(fg_color=fg)

            values = (
                str(order["num_orden"]),
                str(order["fecha_hora"]),
                str(order.get("comprador") or ""),
                f"$ {float(order['total']):,.0f}",
                str(order["medio_pago"]),
                estado,
            )
            for column, value in enumerate(values):
                ctk.CTkLabel(row, text=value).grid(row=0, column=column, padx=6, pady=7, sticky="w")

            actions = ctk.CTkFrame(row, fg_color="transparent")
            actions.grid(row=0, column=6, padx=4, pady=4, sticky="w")
            edit = ctk.CTkButton(actions, text="Editar", width=70, state="normal" if self.orders_unlocked and estado == "activa" else "disabled",
                                command=lambda n=order["num_orden"]: self._edit_order(n))
            edit.pack(side="left", padx=2)
            annul = ctk.CTkButton(actions, text="Anular", width=70, fg_color="#A33A3A", hover_color="#7C2D2D",
                                  state="normal" if self.orders_unlocked and estado == "activa" else "disabled",
                                  command=lambda n=order["num_orden"]: self._annul_order(n))
            annul.pack(side="left", padx=2)

    def _edit_order(self, num_orden: int) -> None:
        order = self.database.get_order(num_orden)
        if not order:
            messagebox.showerror("Orden no encontrada", f"No existe la orden N.º {num_orden}.")
            return

        dialog = ctk.CTkToplevel(self)
        dialog.title(f"Editar orden N.º {num_orden}")
        dialog.geometry("700x560")
        dialog.transient(self)
        dialog.grab_set()
        dialog.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(dialog, text=f"Editar orden N.º {num_orden}", font=ctk.CTkFont(size=18, weight="bold")).grid(row=0, column=0, padx=12, pady=10, sticky="w")
        ctk.CTkLabel(dialog, text="Comprador / Mesa").grid(row=1, column=0, padx=12, sticky="w")
        buyer = ctk.CTkEntry(dialog)
        buyer.insert(0, str(order.get("comprador") or ""))
        buyer.grid(row=2, column=0, padx=12, pady=(4, 8), sticky="ew")

        ctk.CTkLabel(dialog, text="Medio de pago").grid(row=3, column=0, padx=12, sticky="w")
        payment = ctk.CTkComboBox(dialog, values=["Efectivo", "Transferencia", "Sin pago"], state="readonly")
        payment.set(str(order["medio_pago"]))
        payment.grid(row=4, column=0, padx=12, pady=(4, 8), sticky="ew")

        ctk.CTkLabel(dialog, text="Paga con (solo efectivo)").grid(row=5, column=0, padx=12, sticky="w")
        pays = ctk.CTkEntry(dialog)
        pays.insert(0, "" if order.get("paga_con") is None else str(order["paga_con"]))
        pays.grid(row=6, column=0, padx=12, pady=(4, 8), sticky="ew")

        ctk.CTkLabel(dialog, text="Productos y cantidades").grid(row=7, column=0, padx=12, pady=(4, 2), sticky="w")
        items_scroll = ctk.CTkScrollableFrame(dialog)
        items_scroll.grid(row=8, column=0, padx=12, pady=(2, 8), sticky="nsew")
        dialog.grid_rowconfigure(8, weight=1)

        try:
            old_items = json.loads(order["items_json"])
        except (json.JSONDecodeError, TypeError):
            old_items = {}

        quantity_entries = {}
        for index, product in enumerate(self.database.get_products(), start=0):
            frame = ctk.CTkFrame(items_scroll)
            frame.grid(row=index, column=0, sticky="ew", pady=2)
            ctk.CTkLabel(frame, text=f"{product['nombre']} (${float(product['precio']):,.0f})", width=280).pack(side="left", padx=8)
            quantity = ctk.CTkEntry(frame, width=80, justify="center")
            quantity.insert(0, str(int(old_items.get(product["clave"], 0))))
            quantity.pack(side="right", padx=8)
            quantity_entries[product["clave"]] = quantity

        ctk.CTkLabel(dialog, text="Motivo de la modificación").grid(row=9, column=0, padx=12, sticky="w")
        motivo = ctk.CTkEntry(dialog)
        motivo.grid(row=10, column=0, padx=12, pady=(4, 8), sticky="ew")

        def guardar_edicion():
            if not motivo.get().strip():
                messagebox.showerror("Motivo obligatorio", "Indique el motivo de la modificación.")
                return
            items = {}
            try:
                for clave, entry in quantity_entries.items():
                    quantity = max(0, int(entry.get() or 0))
                    if quantity > 0:
                        items[clave] = quantity
            except ValueError:
                messagebox.showerror("Cantidad inválida", "Las cantidades deben ser números enteros.")
                return

            paid = None
            change = None
            if payment.get() == "Efectivo":
                try:
                    paid = float(pays.get() or 0)
                except ValueError:
                    paid = 0
                products = {p["clave"]: p for p in self.database.get_products(only_active=True)}
                total = round(sum(quantity * float(products[clave]["precio"])
                                 for clave, quantity in items.items() if clave in products), 2)
                if paid < total:
                    messagebox.showerror("Monto insuficiente", "Paga con debe ser igual o mayor al total.")
                    return
                change = round(paid - total, 2)

            try:
                self.database.update_order(num_orden, buyer.get(), items, payment.get(), paid, change, motivo.get())
            except Exception as exc:
                messagebox.showerror("No se pudo editar", str(exc))
                return
            dialog.destroy()
            self._refresh_all()
            if self.config["sync_enabled"]:
                threading.Thread(target=self.sync_service.sync_now, name="sync-edited-order", daemon=True).start()
            messagebox.showinfo("Orden modificada", f"La orden N.º {num_orden} fue modificada y marcada para sincronización.")

        ctk.CTkButton(dialog, text="Guardar cambios", command=guardar_edicion).grid(row=11, column=0, padx=12, pady=12, sticky="e")

    def _annul_order(self, num_orden: int) -> None:
        motivo = simpledialog.askstring("Anular orden", f"Motivo para anular la orden N.º {num_orden}:", parent=self)
        if motivo is None:
            return
        if not motivo.strip():
            messagebox.showerror("Motivo obligatorio", "Indique el motivo de la anulación.")
            return
        if not messagebox.askyesno("Confirmar anulación", f"¿Anular la orden N.º {num_orden}?\nEl historial se conservará."):
            return
        try:
            self.database.annul_order(num_orden, motivo)
        except Exception as exc:
            messagebox.showerror("No se pudo anular", str(exc))
            return
        self._refresh_all()
        if self.config["sync_enabled"]:
            threading.Thread(target=self.sync_service.sync_now, name="sync-annulled-order", daemon=True).start()
        messagebox.showinfo("Orden anulada", f"La orden N.º {num_orden} quedó anulada.")

    def _bind_payment_text_click(self, widget) -> None:
        opener = getattr(widget, "_open_dropdown_menu", None)
        if not callable(opener):
            return
        for child in widget.winfo_children():
            if isinstance(child, tk.Entry):
                child.bind("<ButtonRelease-1>", lambda _event: opener(), add="+")

if __name__ == "__main__":
    app = CajaApp()
    app.mainloop()
