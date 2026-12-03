"""Model-driven decoder for Ice encoding 1.1 values found in ConnectedRide replies.

Reads structs, enums, sequences, proxies, class instances (with optional members) and user
exceptions, using the type model in ``data/model.json``. It handles the **compact** slice format
that the cluster uses (no slice sizes, no indirection tables) and, where a slice carries its size,
can skip slices of types missing from the model.

Written from the public Ice encoding specification and checked against replies captured from a cluster
(see ``tests/test_ice_decode.py``). Operation signatures are not interpreted here: pass the declared
type of a single return value (for example ``LogisticBikeData``) to :func:`decode_value`.
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .ice import IceError, Reader

NAMESPACE = "::ConnectedRide::"
PRIMITIVES = {"bool", "byte", "short", "int", "long", "float", "double", "string"}

# Optional member formats (Ice encoding 1.1)
F1, F2, F4, F8, SIZE, VSIZE, FSIZE, CLASS = range(8)
OPTIONAL_END_MARKER = 0xFF

# Slice flags
TYPE_ID_MASK = 0x03
FLAG_HAS_OPTIONAL = 0x04
FLAG_HAS_INDIRECTION = 0x08
FLAG_HAS_SLICE_SIZE = 0x10
FLAG_IS_LAST = 0x20


@dataclass
class Endpoint:
    type: int
    data: bytes

    @property
    def tcp(self) -> tuple[str, int, int, bool] | None:
        """(host, port, timeout ms, compress) for a TCP endpoint (type 1), else None."""
        if self.type != 1:
            return None
        r = Reader(self.data)
        host = r.string()
        port, timeout = r.int_(), r.int_()
        return host, port, timeout, r.bool_()


@dataclass
class Proxy:
    name: str
    category: str
    facet: list[str]
    mode: int
    secure: bool
    protocol: tuple[int, int] | None
    encoding: tuple[int, int] | None
    endpoints: list[Endpoint] = field(default_factory=list)
    adapter_id: str = ""


@dataclass
class Slice:
    type_id: str
    members: dict[str, Any]
    skipped: bytes | None = None  # raw members of a slice that was skipped (unknown type with a slice size)


@dataclass
class UserException:
    slices: list[Slice]

    @property
    def type_id(self) -> str:
        return self.slices[0].type_id

    @property
    def members(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for s in reversed(self.slices):
            out.update(s.members)
        return out

    @property
    def reason(self) -> str:
        return self.members.get("reason", "")


class Model:
    """Type model loaded from ``data/model.json``."""

    def __init__(self, entries: list[dict]) -> None:
        self.by_name = {e["name"]: e for e in entries if "name" in e}

    @classmethod
    def load(cls, path: str | Path | None = None) -> Model:
        p = Path(path) if path else Path(__file__).resolve().parents[2] / "data" / "model.json"
        return cls(json.loads(p.read_text(encoding="utf-8")))

    def kind(self, name: str) -> str | None:
        e = self.by_name.get(name)
        return e["kind"] if e else None

    def enum_decl(self, name: str) -> tuple[int, dict[int, str]]:
        values = self.by_name[name]["values"]
        return max(v for _, v in values), {v: n for n, v in values}


class Decoder:
    def __init__(self, model: Model, reader: Reader, encoding: tuple[int, int] = (1, 1)) -> None:
        self.model, self.r, self.encoding = model, reader, encoding
        self.type_ids: dict[int, str] = {}
        self.instances: dict[int, Any] = {}

    # --- entry point -----------------------------------------------------------------------

    def read(self, type_name: str) -> Any:
        if type_name in PRIMITIVES:
            return self._primitive(type_name, self.r)
        if type_name.endswith("*"):
            return read_proxy(self.r, self.encoding)
        if type_name == "Ice::Identity":
            return {"name": self.r.string(), "category": self.r.string()}
        if type_name == "ByteSeq":
            return self.r.byte_seq()
        if type_name == "Object":
            return self._read_instance()
        if type_name == "IntObjectDict":
            return {self.r.int_(): self._read_instance() for _ in range(self.r.size())}
        kind = self.model.kind(type_name)
        if kind == "enum":
            maximum, names = self.model.enum_decl(type_name)
            v = self.r.enum(maximum)
            return names.get(v, v)
        if kind == "struct":
            return {m["name"]: self.read(m["type"]) for m in self.model.by_name[type_name]["members"]}
        if kind == "class":
            return self._read_instance()
        if type_name.endswith("Seq") and type_name != "Seq":
            element = type_name[:-3]
            return [self.read(element) for _ in range(self.r.size())]
        raise IceError(f"unknown type {type_name!r}")

    # --- primitives ------------------------------------------------------------------------

    @staticmethod
    def _primitive(name: str, r: Reader) -> Any:
        if name == "bool":
            return r.bool_()
        if name == "byte":
            return r.byte()
        if name == "short":
            return struct.unpack("<h", r._take(2))[0]
        if name == "int":
            return r.int_()
        if name == "long":
            return r.long()
        if name == "float":
            return struct.unpack("<f", r._take(4))[0]
        if name == "double":
            return struct.unpack("<d", r._take(8))[0]
        return r.string()

    # --- slices ----------------------------------------------------------------------------

    def _short_name(self, type_id: str) -> str | None:
        if type_id.startswith(NAMESPACE):
            name = type_id[len(NAMESPACE):]
            return name if name in self.model.by_name else None
        return None

    def _read_members(self, type_name: str, flags: int) -> dict[str, Any]:
        entry = self.model.by_name[type_name]
        members = entry.get("members", [])
        out: dict[str, Any] = {}
        for m in members:
            if m.get("optional") is None:
                out[m["name"]] = self.read(m["type"])
        if flags & FLAG_HAS_OPTIONAL:
            by_tag = {m["optional"]: m for m in members if m.get("optional") is not None}
            while True:
                b = self.r.byte()
                if b == OPTIONAL_END_MARKER:
                    break
                tag, fmt = b >> 3, b & 7
                if tag == 30:
                    tag = self.r.byte()
                    if tag == 255:
                        tag = self.r.int_()
                m = by_tag.get(tag)
                if m is None:
                    raise IceError(f"unknown optional tag {tag} in {type_name}")
                out[m["name"]] = self._read_optional(m["type"], fmt)
        return out

    def _read_optional(self, type_name: str, fmt: int) -> Any:
        r = self.r
        if fmt in (F1, F2, F4, F8):
            raw = r._take(1 << fmt)
            return self._from_fixed(type_name, raw)
        if fmt == SIZE:
            n = r.size()
            if self.model.kind(type_name) == "enum":
                _, names = self.model.enum_decl(type_name)
                return names.get(n, n)
            return n
        if fmt == VSIZE and (type_name == "string" or type_name.endswith("Seq")):
            return self.read(type_name)  # strings and sequences start with their own size; no second prefix
        if fmt in (VSIZE, FSIZE):
            n = r.size() if fmt == VSIZE else r.int_()
            sub = Decoder(self.model, Reader(r._take(n)), self.encoding)
            sub.type_ids = self.type_ids
            value = sub.read(type_name)
            if sub.r.remaining():
                raise IceError(f"{sub.r.remaining()} trailing bytes after optional {type_name}")
            return value
        return self._read_instance()

    def _from_fixed(self, type_name: str, raw: bytes) -> Any:
        if type_name in PRIMITIVES and type_name != "string":
            return self._primitive(type_name, Reader(raw))
        if self.model.kind(type_name) == "enum":
            maximum, names = self.model.enum_decl(type_name)
            v = Reader(raw).enum(maximum)
            return names.get(v, v)
        return int.from_bytes(raw, "little")

    def _read_slices(self, exception: bool) -> list[Slice]:
        slices: list[Slice] = []
        while True:
            flags = self.r.byte()
            if exception:
                type_id = self.r.string()
            else:
                mode = flags & TYPE_ID_MASK
                if mode == 1:
                    type_id = self.r.string()
                    self.type_ids[len(self.type_ids) + 1] = type_id
                elif mode == 2:
                    index = self.r.size()
                    if index not in self.type_ids:
                        raise IceError(f"type id index {index} not seen before")
                    type_id = self.type_ids[index]
                else:
                    raise IceError(f"unsupported slice type id mode {mode}")
            if flags & FLAG_HAS_INDIRECTION:
                raise IceError("indirection tables (sliced format with class members) are not supported")
            size = self.r.int_() - 4 if flags & FLAG_HAS_SLICE_SIZE else None
            name = self._short_name(type_id)
            if name is None:
                if size is None:
                    raise IceError(f"unknown type {type_id!r} in a slice without size; cannot skip")
                slices.append(Slice(type_id, {}, self.r._take(size)))
            else:
                slices.append(Slice(type_id, self._read_members(name, flags)))
            if flags & FLAG_IS_LAST:
                return slices

    def _read_instance(self) -> Any:
        index = self.r.size()
        if index == 0:
            return None
        if index != 1:
            if index not in self.instances:
                raise IceError(f"back reference {index} to an unknown instance")
            return self.instances[index]
        slot = len(self.instances) + 2
        slices = self._read_slices(exception=False)
        value: dict[str, Any] = {"__type__": slices[0].type_id}
        for s in reversed(slices):
            value.update(s.members)
        self.instances[slot] = value
        return value


# ---------------------------------------------------------------------------------------------

def read_proxy(r: Reader, encoding: tuple[int, int] = (1, 1)) -> Proxy | None:
    """Read a proxy; returns None for the null proxy."""
    name, category = r.string(), r.string()
    if not name and not category:
        return None
    facet = [r.string() for _ in range(r.size())]
    mode, secure = r.byte(), r.bool_()
    protocol = encoding_ = None
    if encoding >= (1, 1):
        protocol = (r.byte(), r.byte())
        encoding_ = (r.byte(), r.byte())
    endpoints = []
    count = r.size()
    for _ in range(count):
        etype = struct.unpack("<h", r._take(2))[0]
        size = r.int_()
        if size < 6:
            raise IceError("endpoint encapsulation too small")
        r._take(2)  # encapsulation encoding
        endpoints.append(Endpoint(etype, r._take(size - 6)))
    adapter = r.string() if count == 0 else ""
    return Proxy(name, category, facet, mode, secure, protocol, encoding_, endpoints, adapter)


def decode_value(type_name: str, payload: bytes, model: Model | None = None, encoding: tuple[int, int] = (1, 1)) -> Any:
    """Decode a whole reply payload that holds exactly one value of ``type_name``."""
    dec = Decoder(model or Model.load(), Reader(payload), encoding)
    value = dec.read(type_name)
    if dec.r.remaining():
        raise IceError(f"{dec.r.remaining()} trailing bytes after {type_name}")
    return value


def decode_user_exception(payload: bytes, model: Model | None = None) -> UserException:
    """Decode the payload of a reply with status 1 (user exception), compact slice format."""
    dec = Decoder(model or Model.load(), Reader(payload))
    exc = UserException(dec._read_slices(exception=True))
    if dec.r.remaining():
        raise IceError(f"{dec.r.remaining()} trailing bytes after the exception")
    return exc


def decode_object_not_exist(payload: bytes) -> dict[str, Any]:
    """Payload of status 2, 3 and 4 replies: identity, facet and operation."""
    r = Reader(payload)
    name, category = r.string(), r.string()
    facet = [r.string() for _ in range(r.size())]
    return {"name": name, "category": category, "facet": facet, "operation": r.string()}
