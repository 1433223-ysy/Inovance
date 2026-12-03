"""Synchronous IMC100 Ethernet client. One exchange at a time per connection."""

import codecs
import math
import re
import socket
import threading
import time
from dataclasses import dataclass

from .catalog import COMMANDS


class ProtocolError(ValueError):
    """A frame or typed reply does not conform to the expected format."""


class ControllerError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(f"e{code}: {message}")


class ExchangeError(ConnectionError):
    """Connection lost after sending was attempted. Execution outcome is unknown."""


@dataclass(frozen=True)
class JointPosition:
    joint_slots: tuple[float, ...]  # slots 7 and 8 are reserved
    external_axes: tuple[float, ...]


@dataclass(frozen=True)
class CartesianPosition:
    pose: tuple[float, ...]
    arm: tuple[int, ...]
    external_axes: tuple[float, ...]


def _vector(text, size, cast=float):
    try:
        values = tuple(cast(part) for part in text.split(","))
        if len(values) == size and all(math.isfinite(v) for v in values):
            return values
    except (ValueError, OverflowError):
        pass
    raise ProtocolError(f"Expected {size} finite coordinates")


class Client:
    """Use connect() or a with block. No discovery, reconnect or replay."""

    def __init__(self, host, port=2222, *, timeout=5.0, encoding="utf-8"):
        if not host or not 0 < port <= 65535 or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Expected a host, TCP port and positive finite timeout")
        encoding = codecs.lookup(encoding).name
        if encoding not in {"ascii", "utf-8", "gbk", "gb18030"}:
            raise ValueError("Expected ascii, utf-8, gbk or gb18030")
        self.host, self.port, self.timeout, self.encoding = host, port, timeout, encoding
        self._socket = None
        self._lock = threading.RLock()
        self._permit = False

    def connect(self):
        with self._lock:
            if self._socket is None:
                self._socket = socket.create_connection((self.host, self.port), self.timeout)
        return self

    __enter__ = connect

    @property
    def connected(self):
        """Local connection state after the most recent exchange."""
        with self._lock:
            return self._socket is not None

    @property
    def has_permit(self):
        """Whether this client acquired a permit on its current connection."""
        with self._lock:
            return self._permit

    def close(self):
        with self._lock:
            sock, self._socket = self._socket, None
            self._permit = False
            if sock is not None:
                sock.close()

    def __exit__(self, *_):
        self.close()

    def _exchange(self, name, args):
        # Arguments may include protocol structures containing spaces, commas and semicolons.
        fields = [name]
        for arg in args:
            if not isinstance(arg, (str, int, float)) or isinstance(arg, bool):
                raise TypeError("Arguments must be wire strings or numbers")
            if isinstance(arg, float) and not math.isfinite(arg):
                raise ValueError("Expected a finite number")
            field = str(arg)
            if (not field.strip() or any(token in field for token in ("@@", "##", "$$"))
                    or any(ord(c) < 32 or ord(c) == 127 for c in field)):
                raise ValueError("Invalid wire argument")
            if len(field.encode(self.encoding)) > 128:
                raise ValueError("Single parameter exceeds 128 bytes")
            fields.append(field)
        packet = ("@@" + " ".join(fields) + "$$").encode(self.encoding)
        with self._lock:
            sock = self._socket
            if sock is None:
                raise ConnectionError("Connect the client first")
            try:
                deadline = time.monotonic() + self.timeout
                sock.settimeout(self.timeout)
                sock.sendall(packet)
                data = bytearray()
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("Reply deadline reached")
                    sock.settimeout(remaining)
                    chunk = sock.recv(4096)
                    if not chunk:
                        raise EOFError("Incomplete reply")
                    data.extend(chunk)
                    if len(data) > 1024 * 1024:
                        raise ProtocolError("Reply exceeds client limit")
                    if len(data) >= 2 and not data.startswith(b"##"):
                        raise ProtocolError("Invalid reply prefix")
                    end = data.find(b"$$", max(2, len(data) - len(chunk) - 1))
                    if end >= 0:
                        if end + 2 != len(data):
                            raise ProtocolError("Unexpected bytes after reply")
                        reply = data[2:end].decode(self.encoding)
                        break
            except KeyboardInterrupt:
                # The pending reply cannot safely be matched to another command.
                self.close()
                raise ExchangeError(f"{name}: exchange interrupted, execution outcome unknown")
            except (OSError, EOFError, ValueError) as exc:
                self.close()
                raise ExchangeError(f"{name}: exchange failed, execution outcome unknown") from exc
            error = re.fullmatch(r"e(\d+)\s*(?::\s*(.*))?", reply.strip(), re.I | re.S)
            if error:
                raise ControllerError(int(error[1]), error[2] or "")
            return reply

    def query(self, name, *args):
        """Return the reply body unchanged, including '=' on value replies."""
        if COMMANDS[name].access != "read":
            raise ValueError(f"{name} is not a query")
        return self._exchange(name, args)

    def control(self, name, *args):
        if COMMANDS[name].access != "control":
            raise ValueError(f"{name} is not a control command")
        with self._lock:
            if not self._permit:
                raise PermissionError("Acquire the remote permit on this connection first")
            return self._exchange(name, args)

    def _ack(self, name, args=()):
        reply = self._exchange(name, args)
        if reply.strip().lower() != "ok":
            raise ProtocolError(f"{name}: expected acknowledgement")

    def login(self, level, password):
        if level not in (0, 1, 2, 3) or not isinstance(password, str) or " " in password:
            raise ValueError("Invalid user level or password format")
        self._ack("UserLogin", (level, password))

    def logout(self):
        self._ack("UserLogout")

    def acquire(self):
        with self._lock:
            self._ack("AcqPermit")
            self._permit = True

    def release(self):
        with self._lock:
            self._ack("RemovePermit")
            self._permit = False

    def _value(self, name):
        reply = self.query(name)
        if not reply.startswith("="):
            raise ProtocolError(f"{name}: expected a value reply")
        return reply[1:].strip()

    def status(self):
        """Sequential observations, in polling order. Not an atomic snapshot."""
        return {name: self._value(name) for name in
                ("Get_FwVersion", "Get_RobotType", "CurCtrlDev", "Get_Mode",
                 "Get_EStopSts", "Get_MotorSts", "Get_MotionSts", "Get_SysErrSts")}

    def joints(self):
        groups = self._value("Get_RobJPHere").split(";")
        if len(groups) != 2:
            raise ProtocolError("Expected joint and external-axis groups")
        return JointPosition(_vector(groups[0], 8), _vector(groups[1], 6))

    def pose(self):
        groups = self._value("Get_RobPHere").split(";")
        if len(groups) != 3:
            raise ProtocolError("Expected pose, arm and external-axis groups")
        return CartesianPosition(_vector(groups[0], 6), _vector(groups[1], 4, int),
                                 _vector(groups[2], 6))

    def digital_input(self, index):
        if type(index) is not int or index < 0:
            raise ValueError("Expected a non-negative DI index")
        reply = self.query("Get_DI", index)
        if reply not in ("=0", "=1"):
            raise ProtocolError("Expected a digital input bit")
        return reply == "=1"

    def set_digital_output(self, index, state):
        if type(index) is not int or index < 0 or type(state) is not bool:
            raise ValueError("Expected a non-negative DO index and a boolean")
        self._control_ack("Set_DO", index, int(state))

    def set_program_running(self, running):
        if type(running) is not bool:
            raise ValueError("Expected a boolean program state")
        self._control_ack("Prg", "Start" if running else "Stop")

    def move_to_global_point(self, index, speed, precision, *, linear=False):
        """Submit motion to an existing GP in data-stream mode. Does not wait for arrival."""
        if type(index) is not int or not 0 <= index <= 9999:
            raise ValueError("Expected GP index 0..9999")
        if type(speed) is not int or not 1 <= speed <= 100:
            raise ValueError("Expected speed 1..100")
        if type(precision) is not int or not (-2 <= precision <= 200 or 1000 <= precision <= 1200):
            raise ValueError("Invalid interpolation precision")
        if type(linear) is not bool:
            raise ValueError("Expected boolean linear flag")
        self._control_ack("MovLGP" if linear else "MovJGP", f"GP{index}", speed, precision)

    def _control_ack(self, name, *args):
        if self.control(name, *args).strip().lower() != "ok":
            raise ProtocolError(f"{name}: expected acknowledgement")
