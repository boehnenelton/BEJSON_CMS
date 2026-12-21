# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 4 Application Service: Managed Local HTTP Preview Server Lifecycle.

Pure Python — zero Flask dependency. Uses `allow_reuse_address = True`, tracks
its thread/socket cleanly under a lock, and registers an `atexit` shutdown hook
so preview sockets never leak on Admin restart or Ctrl+C.
"""

from __future__ import annotations

import logging

import atexit
import http.server
import os
import socketserver
import threading
from pathlib import Path
from typing import Callable, Optional


class _ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


class PreviewServerManager:
    """Thread-safe local static preview server manager."""

    def __init__(
        self,
        default_directory: Optional[str | Path] = None,
        default_port: int = 8000,
        log_fn: Optional[Callable[[str], None]] = None,
    ):
        self._lock = threading.RLock()
        self._default_directory = str(default_directory) if default_directory else ""
        self._port = int(default_port)
        self._directory = self._default_directory
        self._httpd: Optional[socketserver.TCPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._log_fn = log_fn
        atexit.register(self.stop)

    def _emit(self, msg: str) -> None:
        if self._log_fn is not None:
            try:
                self._log_fn(msg)
                return
            except Exception as exc:
                logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    @property
    def port(self) -> int:
        with self._lock:
            return self._port

    def status(self) -> dict:
        with self._lock:
            return {
                "running": self._running,
                "port": self._port,
                "directory": self._directory,
                "url": f"http://localhost:{self._port}" if self._running else "",
            }

    def start(self, directory: Optional[str | Path] = None, port: Optional[int] = None) -> tuple[bool, str]:
        with self._lock:
            target_dir = str(directory) if directory else self._default_directory
            target_port = int(port) if port is not None else self._port

            if self._running:
                return True, f"Preview server already running on http://localhost:{self._port}"

            if not target_dir or not os.path.exists(target_dir):
                os.makedirs(target_dir, exist_ok=True)

            class _QuietHandler(http.server.SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=target_dir, **kwargs)

                def log_message(self, fmt, *args):
                    pass

            try:
                httpd = _ReusableTCPServer(("127.0.0.1", target_port), _QuietHandler)
            except Exception as exc:
                self._running = False
                self._emit(f"Server error: {exc}")
                return False, f"Failed to start preview server on port {target_port}: {exc}"

            self._httpd = httpd
            self._directory = target_dir
            self._port = target_port
            self._running = True

            def _serve():
                try:
                    httpd.serve_forever()
                except Exception as exc:
                    self._emit(f"Server error: {exc}")
                finally:
                    with self._lock:
                        self._running = False

            t = threading.Thread(target=_serve, name="cms-preview-server", daemon=True)
            self._thread = t
            t.start()
            self._emit(f"Preview server running on http://localhost:{target_port}")
            return True, f"Preview server running on http://localhost:{target_port}"

    def stop(self) -> bool:
        with self._lock:
            httpd = self._httpd
            self._httpd = None
            was_running = self._running
            self._running = False
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception as exc:
                logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
            try:
                httpd.server_close()
            except Exception as exc:
                logging.debug("[CMS] Suppressed non-fatal exception: %s", exc)
            if was_running:
                self._emit("Preview server stopped.")
            return True
        return False
