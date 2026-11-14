"""
Thread-safe Centralized Graceful Shutdown Coordinator.

Ensures signal handlers (SIGTERM, SIGINT) are registered safely in the main thread
without conflicting handler overwrites when the Web UI and Worker Pool run in the
same process, and executes registered shutdown callbacks in LIFO order.
"""

from __future__ import annotations
import os
import signal
import sys
import threading
from typing import Callable, List, Tuple
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ShutdownCoordinator:
    _instance: ShutdownCoordinator | None = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self._callbacks: List[Tuple[str, Callable[[], None]]] = []
        self._stop_event = threading.Event()
        self._handlers_installed = False
        self._shutting_down = False

    @classmethod
    def get_instance(cls) -> ShutdownCoordinator:
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reset coordinator state (primarily for isolated test fixtures)."""
        with cls._lock:
            cls._instance = cls()

    def register(self, callback: Callable[[], None], name: str = "") -> None:
        """Register a cleanup callback to be executed on shutdown (LIFO order)."""
        with self._lock:
            self._callbacks.append((name or getattr(callback, "__name__", "callback"), callback))

    def is_shutting_down(self) -> bool:
        return self._stop_event.is_set()

    def install_signal_handlers(self) -> bool:
        """Install SIGTERM and SIGINT handlers if running on the main thread."""
        with self._lock:
            if self._handlers_installed:
                return True

            if threading.current_thread() is not threading.main_thread():
                logger.debug("Signal handlers skipped: not in main thread.")
                return False

            def _handle_signal(signum: int, frame: object) -> None:
                sig_name = "SIGTERM" if signum == signal.SIGTERM else ("SIGINT" if signum == signal.SIGINT else str(signum))
                logger.info("Received termination signal %s (%d). Triggering graceful shutdown...", sig_name, signum)
                self.trigger_shutdown(signum=signum)

            try:
                signal.signal(signal.SIGTERM, _handle_signal)
                signal.signal(signal.SIGINT, _handle_signal)
                self._handlers_installed = True
                logger.debug("ShutdownCoordinator: Registered SIGTERM and SIGINT handlers.")
                return True
            except (ValueError, AttributeError) as exc:
                logger.warning("Could not register signal handlers (%s). Shutdown coordinator active via events.", exc)
                return False

    def trigger_shutdown(self, signum: int = 15) -> None:
        """Execute registered cleanup callbacks in reverse registration order."""
        with self._lock:
            if self._shutting_down:
                return
            self._shutting_down = True
            self._stop_event.set()
            callbacks_to_run = list(reversed(self._callbacks))

        logger.info("Executing %d shutdown callback(s)...", len(callbacks_to_run))
        for name, cb in callbacks_to_run:
            try:
                logger.info("Running shutdown callback: %s", name)
                cb()
            except Exception as exc:
                logger.error("Error executing shutdown callback '%s': %s", name, exc, exc_info=True)

        logger.info("Graceful shutdown cleanup complete.")


shutdown_coordinator = ShutdownCoordinator.get_instance()

