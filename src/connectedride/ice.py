"""Minimal Ice wire primitives (encoding 1.0/1.1) and Ice protocol frame helpers.

Only what the ConnectedRide control channel needs: fixed-size integers, strings, byte sequences,
encapsulations, and the request/reply framing of Ice protocol 1.0. Written from the public Ice
protocol and encoding specification; not derived from any application code.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

MAGIC = b"IceP"
HEADER_SIZE = 14

# Message types of Ice protocol 1.0
REQUEST, BATCH_REQUEST, REPLY, VALIDATE_CONNECTION, CLOSE_CONNECTION = range(5)
MESSAGE_TYPE_NAMES = {
    REQUEST: "request", BATCH_REQUEST: "batch request", REPLY: "reply",
    VALIDATE_CONNECTION: "validate connection", CLOSE_CONNECTION: "close connection",
}

# Operation modes carried in a request
NORMAL, NONMUTATING, IDEMPOTENT = 0, 1, 2

# Reply status bytes
REPLY_OK, REPLY_USER_EXCEPTION, REPLY_OBJECT_NOT_EXIST, REPLY_FACET_NOT_EXIST, REPLY_OPERATION_NOT_EXIST = range(5)
REPLY_UNKNOWN_LOCAL_EXCEPTION, REPLY_UNKNOWN_USER_EXCEPTION, REPLY_UNKNOWN_EXCEPTION = 5, 6, 7


class IceError(ValueError):
    """Malformed or truncated Ice data."""


class Writer:
    """Append-only Ice encoder (little endian)."""

    def __init__(self) -> None:
        self.buf = bytearray()

    def byte(self, v: int) -> Writer:
        self.buf += struct.pack("<B", v)
        return self

    def bool_(self, v: bool) -> Writer:
        return self.byte(1 if v else 0)

    def int_(self, v: int) -> Writer:
        self.buf += struct.pack("<i", v)
        return self

    def long(self, v: int) -> Writer:
        self.buf += struct.pack("<q", v)
        return self

    def size(self, n: int) -> Writer:
        """Ice compact size: one byte below 255, otherwise 0xFF followed by an int."""
        if n < 0:
            raise IceError("negative size")
        if n < 255:
            return self.byte(n)
        self.byte(255)
        return self.int_(n)

    def string(self, s: str) -> Writer:
        raw = s.encode("utf-8")
        self.size(len(raw))
        self.buf += raw
        return self

    def raw(self, b: bytes) -> Writer:
        self.buf += b
        return self

    def byte_seq(self, b: bytes) -> Writer:
        self.size(len(b))
        self.buf += b
        return self

    def enum(self, value: int, max_value: int) -> Writer:
        """Enum: one byte if the largest enumerator fits in 0..127, else short or int (Ice encoding rule)."""
        if max_value < 127:
            return self.byte(value)
        if max_value < 32767:
            self.buf += struct.pack("<h", value)
            return self
        return self.int_(value)

    def bytes(self) -> bytes:
        return bytes(self.buf)


class Reader:
    """Sequential Ice decoder over a bytes object."""

    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.data = data
        self.pos = pos

    def _take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise IceError(f"truncated: need {n} bytes at {self.pos}, have {len(self.data) - self.pos}")
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def byte(self) -> int:
        return self._take(1)[0]

    def bool_(self) -> bool:
        return self.byte() != 0

    def int_(self) -> int:
        return struct.unpack("<i", self._take(4))[0]

    def long(self) -> int:
        return struct.unpack("<q", self._take(8))[0]

    def size(self) -> int:
        n = self.byte()
        if n == 255:
            n = self.int_()
            if n < 0:
                raise IceError("negative size")
        return n

    def string(self) -> str:
        return self._take(self.size()).decode("utf-8")

    def byte_seq(self) -> bytes:
        return self._take(self.size())

    def enum(self, max_value: int) -> int:
        if max_value < 127:
            return self.byte()
        if max_value < 32767:
            return struct.unpack("<h", self._take(2))[0]
        return self.int_()

    def remaining(self) -> int:
        return len(self.data) - self.pos


# ---------------------------------------------------------------------------------------------
# Framing

@dataclass
class Header:
    protocol: tuple[int, int]
    encoding: tuple[int, int]
    message_type: int
    compression: int
    size: int

    @property
    def type_name(self) -> str:
        return MESSAGE_TYPE_NAMES.get(self.message_type, f"unknown({self.message_type})")


def build_header(message_type: int, total_size: int, protocol: tuple[int, int] = (1, 0), encoding: tuple[int, int] = (1, 0), compression: int = 0) -> bytes:
    return MAGIC + bytes([protocol[0], protocol[1], encoding[0], encoding[1], message_type, compression]) + struct.pack("<i", total_size)


def parse_header(data: bytes) -> Header:
    if len(data) < HEADER_SIZE:
        raise IceError("frame shorter than the 14 byte header")
    if data[:4] != MAGIC:
        raise IceError(f"bad magic {data[:4]!r}, expected {MAGIC!r}")
    pm, pn, em, en, mt, comp = data[4:10]
    (size,) = struct.unpack("<i", data[10:14])
    return Header((pm, pn), (em, en), mt, comp, size)


def encapsulation(params: bytes, encoding: tuple[int, int] = (1, 1)) -> bytes:
    """An encapsulation: int size (including these 4 bytes and the 2 encoding bytes), encoding major/minor, payload."""
    return struct.pack("<i", len(params) + 6) + bytes(encoding) + params


def parse_encapsulation(r: Reader) -> tuple[tuple[int, int], bytes]:
    size = r.int_()
    if size < 6:
        raise IceError("encapsulation size below 6")
    major, minor = r.byte(), r.byte()
    return (major, minor), r._take(size - 6)


@dataclass
class Request:
    request_id: int
    identity_name: str
    identity_category: str
    facet: list[str] = field(default_factory=list)
    operation: str = ""
    mode: int = NORMAL
    context: dict[str, str] = field(default_factory=dict)
    encoding: tuple[int, int] = (1, 1)
    params: bytes = b""


def build_request(req: Request, protocol: tuple[int, int] = (1, 0)) -> bytes:
    w = Writer()
    w.int_(req.request_id)
    w.string(req.identity_name).string(req.identity_category)
    w.size(len(req.facet))
    for f in req.facet:
        w.string(f)
    w.string(req.operation).byte(req.mode)
    w.size(len(req.context))
    for k, v in req.context.items():
        w.string(k).string(v)
    body = w.bytes() + encapsulation(req.params, req.encoding)
    return build_header(REQUEST, HEADER_SIZE + len(body), protocol) + body


def parse_request(frame: bytes) -> Request:
    h = parse_header(frame)
    if h.message_type != REQUEST:
        raise IceError(f"not a request frame ({h.type_name})")
    if h.compression == 2:
        raise IceError("compressed frames are not supported")
    r = Reader(frame, HEADER_SIZE)
    rid = r.int_()
    name, cat = r.string(), r.string()
    facet = [r.string() for _ in range(r.size())]
    op = r.string()
    mode = r.byte()
    ctx = {}
    for _ in range(r.size()):
        k = r.string()
        ctx[k] = r.string()
    enc, params = parse_encapsulation(r)
    return Request(rid, name, cat, facet, op, mode, ctx, enc, params)


def build_reply(request_id: int, status: int, payload: bytes = b"", encoding: tuple[int, int] = (1, 1), protocol: tuple[int, int] = (1, 0)) -> bytes:
    body = struct.pack("<i", request_id) + bytes([status])
    if status == REPLY_OK or status == REPLY_USER_EXCEPTION:
        body += encapsulation(payload, encoding)
    else:
        body += payload
    return build_header(REPLY, HEADER_SIZE + len(body), protocol) + body


def parse_reply(frame: bytes) -> tuple[int, int, bytes]:
    """Return (request_id, status, payload). For OK and user-exception replies the payload is the encapsulation body."""
    h = parse_header(frame)
    if h.message_type != REPLY:
        raise IceError(f"not a reply frame ({h.type_name})")
    r = Reader(frame, HEADER_SIZE)
    rid = r.int_()
    status = r.byte()
    if status in (REPLY_OK, REPLY_USER_EXCEPTION):
        _, payload = parse_encapsulation(r)
        return rid, status, payload
    return rid, status, frame[r.pos:]
