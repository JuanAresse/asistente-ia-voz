"""Límite de tasa configurable por IP para conexiones WebSocket y Turnos nuevos."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import WebSocket


class RateLimiter:
    """Ventana deslizante en memoria por IP y tipo de operación.

    El backend se ejecuta con un solo proceso, por lo que este estado en memoria es
    suficiente para proteger la instancia pública. Un límite de 0 desactiva ese cupo.
    """

    def __init__(
        self,
        *,
        window_seconds: float,
        max_ws_connections: int,
        max_turns: int,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        self._window_seconds = window_seconds
        self._limites = {"ws": max_ws_connections, "turn": max_turns}
        self._reloj = reloj
        self._eventos: dict[tuple[str, str], deque[float]] = {}
        self._lock = threading.Lock()

    def permitir(self, bucket: str, ip: str) -> tuple[bool, int]:
        """Registra un intento si cabe en la ventana y devuelve (permitido, espera_segundos)."""
        limite = self._limites.get(bucket, 0)
        if limite <= 0:
            return True, 0
        ahora = self._reloj()
        with self._lock:
            clave = (bucket, ip)
            eventos = self._eventos.setdefault(clave, deque())
            inicio_ventana = ahora - self._window_seconds
            while eventos and eventos[0] <= inicio_ventana:
                eventos.popleft()
            if len(eventos) >= limite:
                espera = self._window_seconds - (ahora - eventos[0])
                return False, max(1, math.ceil(espera))
            eventos.append(ahora)
            return True, 0

    def limpiar(self) -> None:
        """Vacía el estado (útil en pruebas)."""
        with self._lock:
            self._eventos.clear()


def ip_desde_websocket(websocket: WebSocket) -> str:
    """Obtiene la IP del cliente respetando proxies inversos habituales (X-Forwarded-For)."""
    forwarded = websocket.headers.get("x-forwarded-for")
    if forwarded:
        primera = forwarded.split(",", 1)[0].strip()
        if primera:
            return primera
    real_ip = websocket.headers.get("x-real-ip")
    if real_ip and real_ip.strip():
        return real_ip.strip()
    if websocket.client is not None and websocket.client.host:
        return websocket.client.host
    return "desconocida"
