"""Sincronización HTTP entre SQLite y Google Apps Script."""

from __future__ import annotations

import threading
import time
from typing import Callable

import requests

from database import Database


class SyncService:
    def __init__(
        self,
        database: Database,
        config_provider: Callable[[str], object],
        on_status: Callable[[bool, int, str], None] | None = None,
        interval: float = 15.0,
    ) -> None:
        self.database = database
        self.config_provider = config_provider
        self.on_status = on_status
        self.interval = interval
        self._stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self._last_sync_attempt = time.monotonic()
        self._baseline_pending = self.database.pending_count()

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self._stop_event.clear()
        self.thread = threading.Thread(target=self._loop, name="sync-google-sheets", daemon=True)
        self.thread.start()
        if bool(self.config_provider("sync_enabled")):
            mode = str(self.config_provider("sync_mode") or "cada_tiempo")
            if mode != "manual":
                threading.Thread(target=self.sync_now, name="sync-startup", daemon=True).start()

    def stop(self) -> None:
        self._stop_event.set()

    def _emit(self, online: bool, pending: int, message: str = "") -> None:
        if self.on_status:
            self.on_status(online, pending, message)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            enabled = bool(self.config_provider("sync_enabled"))
            mode = str(self.config_provider("sync_mode") or "cada_tiempo")

            if not enabled:
                self._emit(False, self.database.pending_count(), "Sincronización deshabilitada")

            if enabled:
                should_sync = False

                if mode == "cada_tiempo":
                    minutes = float(self.config_provider("sync_interval_minutes") or 15)
                    should_sync = time.monotonic() - self._last_sync_attempt >= max(1, minutes * 60)
                elif mode == "cada_ordenes":
                    threshold = int(self.config_provider("sync_every_orders") or 10)
                    pending = self.database.pending_count()
                    should_sync = pending - self._baseline_pending >= max(1, threshold)

                if should_sync:
                    self._last_sync_attempt = time.monotonic()
                    self.sync_now(reset_baseline=True)
                if mode == "manual":
                    pending = self.database.pending_count()
                    self._emit(pending == 0, pending, "Modo manual")

            self._stop_event.wait(1)

    def sync_now(self, reset_baseline: bool = False) -> None:
        pending_orders = self.database.pending_orders()
        pending = len(pending_orders)
        webhook_url = str(self.config_provider("webhook_url") or "").strip()
        api_key = str(self.config_provider("api_key") or "").strip()

        if not webhook_url:
            self._emit(False, pending, "Webhook no configurado")
            return
        if not pending_orders:
            self._emit(True, 0, "Todo sincronizado")
            return

        try:
            response = requests.post(
                webhook_url,
                json={"ordenes": pending_orders, "api_key": api_key},
                timeout=6,
                allow_redirects=True,
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("status") != "ok":
                raise RuntimeError(payload.get("message", "Respuesta no válida del webhook"))
            procesadas = payload.get("procesadas", [])
            if isinstance(procesadas, list):
                numeros = [int(value) for value in procesadas]
            else:
                numeros = [int(order["num_orden"]) for order in pending_orders]
            if numeros:
                self.database.mark_synced(numeros)
            remaining = self.database.pending_count()
            self._emit(remaining == 0, remaining, "Todo sincronizado" if remaining == 0 else f"Pendientes: {remaining}")
        except (requests.RequestException, ValueError, RuntimeError) as exc:
            remaining = self.database.pending_count()
            self._emit(False, remaining, str(exc))
        finally:
            if reset_baseline:
                self._baseline_pending = self.database.pending_count()

    def fetch_products(self) -> list[dict]:
        webhook_url = str(self.config_provider("webhook_url") or "").strip()
        api_key = str(self.config_provider("api_key") or "").strip()
        if not webhook_url:
            raise RuntimeError("Configure primero la URL del webhook")
        response = requests.get(webhook_url, params={"api_key": api_key}, timeout=6, allow_redirects=True,
                                headers={"Authorization": f"Bearer {api_key}"})
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "ok":
            raise RuntimeError(payload.get("message", "Respuesta no válida del webhook"))
        productos = payload.get("productos", [])
        if not isinstance(productos, list):
            raise RuntimeError("Formato de productos no válido")
        return productos
