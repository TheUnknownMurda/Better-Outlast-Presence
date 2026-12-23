"""Shows the card on Discord, and keeps it there.

The Discord app listens on a local pipe for exactly this. The connection lives
in a thread of its own, so a Discord that is slow, frozen or restarting never
holds up the reading of the game log. On top of the pipe this takes care of
three things:

  * identical cards are never sent twice,
  * Discord drops what comes faster than five updates in twenty seconds, so a
    burst is held back and only its last card goes out,
  * a missing or restarted Discord is retried for as long as there is a card
    to show.
"""

import collections
import ctypes
import ctypes.wintypes as wt
import json
import logging
import msvcrt
import os
import struct
import threading
import time
import uuid

import config
import strings

log = logging.getLogger(__name__)

# Discord takes the next free number when several of its apps run (Stable,
# PTB, Canary). Tests set their own, so that they never reach the real one.
PIPES = os.environ.get("BETTER_OUTLAST_DISCORD_PIPE", r"\\.\pipe\discord-ipc-")
PIPE_COUNT = 10

REPLY_TIMEOUT = 5.0         # how long Discord has to answer
REFUSED_DELAY = 60.0        # wait after Discord refused the application itself
BURST, BURST_WINDOW = 5, 21.0   # Discord's own twenty seconds, and one to spare

# Discord refuses a whole card over one text outside of these bounds.
MIN_TEXT, MAX_TEXT = 2, 128

# What the client is doing, each worded by the "link_" strings.
WAITING = "wait"            # nothing to show
LINKED = "on"
MISSING = "missing"         # something to show, but no Discord app
REFUSED = "refused"

_HANDSHAKE, _FRAME, _CLOSE, _PING, _PONG = range(5)

_peek = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
_peek.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p,
                  ctypes.POINTER(wt.DWORD), ctypes.c_void_p]


class NotRunning(OSError):
    """No Discord app is listening."""


class Refused(OSError):
    """Discord does not want this application."""


class Rejected(ValueError):
    """Discord does not want this card. The connection is still fine."""


def to_activity(payload):
    """GameInfo's flat payload in the shape Discord wants, minus what it would refuse."""
    clean = {}
    for key, value in payload.items():
        if isinstance(value, str):
            value = value.strip()[:MAX_TEXT]
            if len(value) < MIN_TEXT:
                continue
        if value is not None:
            clean[key] = value

    activity = {"type": 0}
    for key in ("details", "state", "buttons", "status_display_type"):
        if key in clean:
            activity[key] = clean[key]
    if "start" in clean:
        activity["timestamps"] = {"start": clean["start"]}
    assets = {key: clean[key] for key in ("large_image", "large_text", "small_image", "small_text")
              if key in clean}
    if assets:
        activity["assets"] = assets
    if "party_id" in clean and "party_size" in clean:
        activity["party"] = {"id": clean["party_id"], "size": clean["party_size"]}
    return activity


def _object(value):
    """Discord's answers are read without trusting them to be well formed."""
    return value if isinstance(value, dict) else {}


class Pipe:
    """One connection to the Discord app: JSON messages behind an 8 byte header."""

    status = LINKED

    def __init__(self, prefix=None):
        self.prefix = prefix or PIPES
        self._pipe = None

    def connect(self, app_id):
        """Attach to the first Discord app that is there. Returns the user's name."""
        for number in range(PIPE_COUNT):
            try:
                self._pipe = open("%s%d" % (self.prefix, number), "r+b", buffering=0)
                break
            except OSError:
                continue
        else:
            raise NotRunning("no Discord app")
        self._send(_HANDSHAKE, {"v": 1, "client_id": app_id})
        kind, message = self._read(time.monotonic() + REPLY_TIMEOUT)
        if kind != _FRAME or message.get("evt") != "READY":
            raise Refused(message.get("message") or "?")
        user = _object(_object(message.get("data")).get("user"))
        return str(user.get("global_name") or user.get("username") or "")

    def show(self, activity):
        nonce = uuid.uuid4().hex
        self._send(_FRAME, {"cmd": "SET_ACTIVITY", "nonce": nonce,
                            "args": {"pid": os.getpid(), "activity": activity}})
        deadline = time.monotonic() + REPLY_TIMEOUT
        while True:
            if not self._available():
                if time.monotonic() > deadline:
                    return          # busy, as it can be while a game loads: it catches up
                time.sleep(0.01)
                continue
            message = self._receive(deadline)
            if message.get("nonce") == nonce:
                break
        if message.get("evt") == "ERROR":
            raise Rejected(_object(message.get("data")).get("message") or "?")

    def poll(self):
        """Answer what Discord sent meanwhile. Raises once it has left."""
        while self._available():
            self._receive(time.monotonic() + REPLY_TIMEOUT)

    def close(self):
        pipe, self._pipe = self._pipe, None
        if pipe:
            try:
                pipe.close()
            except OSError:
                pass

    def _receive(self, deadline):
        kind, message = self._read(deadline)
        if kind == _PING:
            self._send(_PONG, message)
        elif kind == _CLOSE:
            raise ConnectionError(message.get("message") or "closed")
        return message

    def _send(self, kind, message):
        data = json.dumps(message, separators=(",", ":")).encode("ascii")
        left = memoryview(struct.pack("<II", kind, len(data)) + data)
        while left:
            left = left[self._pipe.write(left):]

    def _available(self):
        """How many bytes are waiting. A plain read would block until there are some."""
        waiting = wt.DWORD()
        if not _peek(msvcrt.get_osfhandle(self._pipe.fileno()), None, 0, None,
                     ctypes.byref(waiting), None):
            raise ConnectionError("closed")
        return waiting.value

    def _read(self, deadline):
        kind, length = struct.unpack("<II", self._exactly(8, deadline))
        data = self._exactly(length, deadline)
        return kind, _object(json.loads(data.decode("utf-8"))) if data else {}

    def _exactly(self, size, deadline):
        data = bytearray()
        while len(data) < size:
            waiting = self._available()
            if waiting:
                data += self._pipe.read(min(waiting, size - len(data)))
            elif time.monotonic() > deadline:
                raise TimeoutError("no answer")
            else:
                time.sleep(0.01)
        return bytes(data)


class DryPipe:
    """Stands in for Discord, which never hears of it."""

    def __init__(self, status="dry", say=False):
        self.status = status
        self._say = say

    def connect(self, app_id):
        return ""

    def show(self, activity):
        if self._say:
            log.info("%s", strings.ui("msg_would_send", card=json.dumps(activity, ensure_ascii=False)))

    def poll(self):
        pass

    def close(self):
        pass


def probe(app_id, prefix=None):
    """Say hello and leave, showing nothing. Returns the user's name, or raises."""
    pipe = Pipe(prefix)
    try:
        return pipe.connect(app_id)
    finally:
        pipe.close()


class PresenceClient:
    def __init__(self, pipe=None, app_id=None):
        self._pipe = pipe or Pipe()
        self._app_id = app_id or config.APP_ID
        self.status = WAITING
        self.shown = None           # the card Discord has, as sent
        self.updates = 0
        self._wanted = None
        self._hidden = False
        self._connected = False
        self._told_missing = False
        self._retry_at = 0.0
        self._sent_at = collections.deque(maxlen=BURST)
        self._wake = threading.Event()
        self._closing = False
        self._thread = threading.Thread(target=self._run, name="discord", daemon=True)
        self._thread.start()

    # -- asked by the rest of the tool ---------------------------------------

    def set(self, payload):
        """The card to show, or None for none. Only the last one asked for counts."""
        wanted = to_activity(payload) if payload else None
        if wanted != self._wanted:
            self._wanted = wanted
            self._wake.set()

    @property
    def hidden(self):
        return self._hidden

    @hidden.setter
    def hidden(self, hidden):
        """Take the card off Discord without forgetting it."""
        if hidden != self._hidden:
            self._hidden = hidden
            log.info("%s", strings.ui("msg_hidden" if hidden else "msg_shown"))
            self._wake.set()

    def close(self, timeout=3.0):
        """Leave Discord, which takes the card down at once."""
        self._closing = True
        self._wake.set()
        self._thread.join(timeout)

    # -- in the connection's own thread --------------------------------------

    def _run(self):
        while not self._closing:
            self._wake.wait(self._patience())
            self._wake.clear()
            if self._closing:
                break
            try:
                self._step()
            except Rejected as exc:
                # Kept as the shown card: the same one would be refused again.
                log.warning("%s", strings.ui("msg_rejected", error=exc))
            except Refused as exc:
                self._leave(REFUSED, REFUSED_DELAY)
                log.warning("%s", strings.ui("msg_refused", error=exc))
            except NotRunning:
                self._leave(MISSING, config.RECONNECT_DELAY)
                if not self._told_missing:
                    self._told_missing = True
                    log.warning("%s", strings.ui("msg_no_discord", seconds=round(config.RECONNECT_DELAY)))
            except (OSError, ValueError, struct.error) as exc:
                log.debug("Discord: %r", exc)
                lost = self._connected
                self._leave(MISSING, config.RECONNECT_DELAY)
                if lost:
                    log.warning("%s", strings.ui("msg_lost", seconds=round(config.RECONNECT_DELAY)))
        self._leave(WAITING, 0)

    def _target(self):
        return None if self._hidden else self._wanted

    def _next_update(self):
        """When Discord takes another card."""
        if not self._sent_at:
            return 0.0
        after = self._sent_at[-1] + config.RPC_MIN_INTERVAL
        if len(self._sent_at) == BURST:
            after = max(after, self._sent_at[0] + BURST_WINDOW)
        return after

    def _patience(self):
        """How long there is nothing to do. None until something is asked."""
        now = time.monotonic()
        if not self._connected:
            return None if self._target() is None else max(0.02, self._retry_at - now)
        if self._target() not in (None, self.shown):
            return min(1.0, max(0.02, self._next_update() - now))
        return 1.0                  # pings, and Discord closing

    def _step(self):
        target = self._target()
        if target is None:
            if self.shown is not None and not self._hidden:
                log.info("%s", strings.ui("msg_cleared"))
            self._leave(WAITING, 0)
            return
        if not self._connected:
            if time.monotonic() < self._retry_at:
                return
            self._pipe.connect(self._app_id)
            self._connected, self.status = True, self._pipe.status
            self._told_missing = False
            if self.status == LINKED:
                log.info("%s", strings.ui("msg_connected"))
        self._pipe.poll()
        if target != self.shown and time.monotonic() >= self._next_update():
            self._sent_at.append(time.monotonic())
            self.shown = target
            self.updates += 1
            self._pipe.show(target)

    def _leave(self, status, delay):
        self._pipe.close()
        self._connected = False
        self.shown = None
        self.status = status
        self._retry_at = time.monotonic() + delay
