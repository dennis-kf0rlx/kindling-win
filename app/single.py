"""One Kindling window at a time.

Two windows on the same folder are two wizards writing the same `state.json` and
the same `installer.img`; the second one that finishes wins and the other one's
build is silently overwritten. So the app takes a local port as its own little
mutex: whoever binds it is the running instance, and a second launch tells the
first one to come to the front and exits.

A port rather than a mutex because it is the same code on every platform and
needs no ctypes (see app/dpi.py for the one file allowed to use it).
"""
from __future__ import annotations

import socket
import threading

HOST = "127.0.0.1"
PORT = 47821          # arbitrary, stable, and not used by anything else here
HELLO = b"raise\n"


class Single:
    """Claim the port, and listen for a second launch asking to be shown."""

    def __init__(self, port: int = PORT, host: str = HOST) -> None:
        self.port = port
        self.host = host
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._requests = 0

    # -- claiming ---------------------------------------------------------
    def acquire(self) -> bool:
        """True when this process is the one running instance."""
        if self._socket is not None:
            return True
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):      # Windows
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:                                           # POSIX
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((self.host, self.port))
            sock.listen(2)
            # A timeout keeps the listener thread from sitting in accept() after
            # release(): closing a socket another thread is blocked on does not
            # wake it on every platform, and the port would stay taken.
            sock.settimeout(0.5)
        except OSError:
            sock.close()
            return False
        self._socket = sock
        self._thread = threading.Thread(target=self._serve, name="single",
                                        daemon=True)
        self._thread.start()
        return True

    def notify_existing(self, timeout: float = 1.0) -> bool:
        """Ask the running instance to show itself. False if nobody answered."""
        try:
            with socket.create_connection((self.host, self.port),
                                          timeout=timeout) as conn:
                conn.sendall(HELLO)
            return True
        except OSError:
            return False

    def release(self) -> None:
        sock, self._socket = self._socket, None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            # wait for accept() to notice: the port is only free once the
            # listener is really gone
            thread.join(timeout=2.0)

    # -- being asked ------------------------------------------------------
    def _serve(self) -> None:
        sock = self._socket
        while sock is not None and self._socket is sock:
            try:
                conn, _ = sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with conn:
                try:
                    conn.recv(len(HELLO))
                except OSError:
                    pass
                with self._lock:
                    self._requests += 1

    def take_request(self) -> bool:
        """True once per second launch that asked to be shown."""
        with self._lock:
            if self._requests:
                self._requests -= 1
                return True
            return False
