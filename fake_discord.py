"""A stand-in for the Discord app, for the tests.

It listens on a pipe of its own, so the tests never reach the real Discord
nor change anyone's status.
"""

import _winapi
import json
import struct
import threading
import time
import uuid

HANDSHAKE, FRAME, CLOSE, PING, PONG = range(5)
_ALREADY_CONNECTED = 535


class FakeDiscord:
    def __init__(self, prefix=None, refuse=False, reject=False, silent=False):
        self.prefix = prefix or r"\\.\pipe\better-outlast-test-%s-" % uuid.uuid4().hex
        self.refuse, self.reject, self.silent = refuse, reject, silent
        self.app_id = None
        self.cards = []             # (time, activity) of every update
        self.connections = 0
        self.pongs = 0
        self.linked = threading.Event()
        self.left = threading.Event()
        self._handle = None
        self._kick = self._stop = False
        self._lock = threading.Lock()
        self._listening = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        self._listening.wait(5)     # or the first one to call could find nobody

    @property
    def last(self):
        return self.cards[-1][1] if self.cards else None

    def wait_for(self, count, timeout=5.0):
        """True once that many cards arrived."""
        deadline = time.monotonic() + timeout
        while len(self.cards) < count and time.monotonic() < deadline:
            time.sleep(0.01)
        return len(self.cards) >= count

    def ping(self):
        self._send(PING, {"hello": 1})

    def kick(self):
        """Close the connection, as Discord does when it quits."""
        self._kick = True

    def stop(self):
        self._stop = self._kick = True
        try:                        # wake the server up if it waits for a client
            _winapi.CloseHandle(_winapi.CreateFile(
                self.prefix + "0", _winapi.GENERIC_READ, 0, _winapi.NULL,
                _winapi.OPEN_EXISTING, 0, _winapi.NULL))
        except OSError:
            pass
        self._thread.join(2)

    def _serve(self):
        while not self._stop:
            handle = _winapi.CreateNamedPipe(
                self.prefix + "0", _winapi.PIPE_ACCESS_DUPLEX, 0,
                _winapi.PIPE_UNLIMITED_INSTANCES, 65536, 65536, 0, _winapi.NULL)
            self._listening.set()
            try:
                _winapi.ConnectNamedPipe(handle, False)
            except OSError as exc:
                if exc.winerror != _ALREADY_CONNECTED:
                    raise
            if self._stop:
                _winapi.CloseHandle(handle)
                return
            self._handle, self._kick = handle, False
            self.connections += 1
            self.left.clear()
            try:
                self._talk()
            except OSError:
                pass                # the client left
            finally:
                with self._lock:
                    self._handle = None
                    _winapi.CloseHandle(handle)
                self.linked.clear()
                self.left.set()

    def _talk(self):
        while not self._kick:
            if _winapi.PeekNamedPipe(self._handle, 0)[0] < 8:
                time.sleep(0.005)
                continue
            kind, length = struct.unpack("<II", self._read(8))
            message = json.loads(self._read(length))
            if kind == HANDSHAKE:
                if self.refuse:
                    self._send(CLOSE, {"code": 4000, "message": "Invalid Client ID"})
                    return
                self.app_id = message["client_id"]
                self._send(FRAME, {"cmd": "DISPATCH", "evt": "READY",
                                   "data": {"user": {"username": "tester", "global_name": "Tester"}}})
                self.linked.set()
            elif kind == PONG:
                self.pongs += 1
            elif kind == FRAME and message.get("cmd") == "SET_ACTIVITY":
                self.cards.append((time.monotonic(), message["args"]["activity"]))
                if self.silent:
                    continue
                answer = {"cmd": "SET_ACTIVITY", "nonce": message["nonce"], "evt": None,
                          "data": message["args"]["activity"]}
                if self.reject:
                    answer.update(evt="ERROR", data={"code": 4000, "message": "child \"activity\" fails"})
                self._send(FRAME, answer)

    def _read(self, size):
        data = b""
        while len(data) < size:
            data += _winapi.ReadFile(self._handle, size - len(data))[0]
        return data

    def _send(self, kind, message):
        data = json.dumps(message).encode("utf-8")
        with self._lock:
            if self._handle is not None:
                _winapi.WriteFile(self._handle, struct.pack("<II", kind, len(data)) + data)
