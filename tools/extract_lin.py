#!/usr/bin/env python3
"""Extract the LIN / cradle enumerations and BLE UUIDs from an apktool-decoded APK into data/lin.json.

These are Kotlin enums and string constants in the `com.bmw.connride.lin` and cradle packages. Only
names, ordinals, numeric constants and UUID strings are read; no logic is copied.

Usage: extract_lin.py <apktool-output-dir> [--out FILE]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

LIN_ENUMS = {
    "lin/LinConnectionStatus": "LinConnectionStatus",
    "lin/MmcFocus": "MmcFocus",
    "lin/MmcFocusPriority": "MmcFocusPriority",
    "lin/PassKeyResult": "PassKeyResult",
    "lin/BikeDataResetType": "BikeDataResetType",
    "lin/serial/BaudRate": "BaudRate",
    "lin/serial/MountType": "MountType",
    "lin/serial/LinSource": "LinSource",
}
BIKE_DATA_ENUMS = ["AbsStatus", "AscStatus", "DisplayPopupInstrumentCluster", "FuelLevelWarningLight", "Gear",
                   "HandlebarType", "IgnitionStatus", "KombiType", "OilLevel", "WarningLight"]
CRADLE_BLE = {"v": "gen1", "z": "gen2"}
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def find(root: Path, rel: str) -> Path | None:
    hits = sorted(root.glob(f"smali*/com/bmw/connride/{rel}.smali"))
    return hits[0] if hits else None


def parse_kotlin_enum(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^\.method static constructor <clinit>\(\)V\n(.*?)^\.end method", text, re.S | re.M)
    if not m:
        return []
    regs_i: dict[str, int] = {}
    regs_s: dict[str, str] = {}
    out: list[dict] = []
    init = re.compile(r"invoke-direct(?:/range)? \{([^}]*)\}, L[^;]+;-><init>\(Ljava/lang/String;I(I*)\)V")
    for raw in m.group(1).splitlines():
        line = raw.strip()
        ms = re.match(r'const-string ([vp]\d+), "((?:[^"\\]|\\.)*)"', line)
        if ms:
            regs_s[ms.group(1)] = ms.group(2)
            continue
        mc = re.match(r"const(?:/4|/16|/high16)? ([vp]\d+), (-?0x[0-9a-f]+|-?\d+)", line)
        if mc:
            regs_i[mc.group(1)] = int(mc.group(2), 16) if "x" in mc.group(2) else int(mc.group(2))
            continue
        mi = init.match(line)
        if mi:
            regs = [r.strip() for r in mi.group(1).split(",")]
            if len(regs) >= 3 and regs[1] in regs_s:
                entry = {"name": regs_s[regs[1]], "ordinal": regs_i.get(regs[2])}
                extra = [regs_i.get(r) for r in regs[3:]]
                if extra:
                    entry["values"] = extra
                out.append(entry)
    return out


ELEMENT = re.compile(
    r'const-string (v\d+), "([^"]+)"\s+(?:const/4 v\d+, 0x[01]\s+)?'
    r"invoke-virtual \{v\d+, \1(?:, v\d+)?\}, L[^;]+;->\w+\(Ljava/lang/String;Z\)V"
)


def bike_data_schema(root: Path) -> dict[str, list[str]]:
    """JSON element names, in order, of each kotlinx.serialization serializer under com.bmw.connride.lin.BikeData."""
    out: dict[str, list[str]] = {}
    for q in sorted(root.glob("smali*/com/bmw/connride/lin/BikeData*$$serializer.smali")):
        names = ELEMENT.findall(q.read_text(encoding="utf-8", errors="replace"))
        if names:
            out[q.stem.replace("$$serializer", "")] = [n for _, n in names]
    return out


def _method(text: str, sig: str) -> str:
    m = re.search(r"^\.method [^\n]*" + sig + r"[^\n]*\n(.*?)^\.end method", text, re.S | re.M)
    return m.group(1) if m else ""


def _frame_ids(body: str) -> tuple[int | None, int | None]:
    """(uart_id, can_id) from a frame class's `b(FrameMessageIdType)` id selector.

    The selector is a two-way `when`: case 1 (CAN) falls to a labelled constant, case 2 (UART) loads a
    constant and jumps to the shared return. -1 means "not present on this transport" and is reported as 255.
    If the UART constant reuses the register that held the case index 1, the id is 1.
    """
    lines = [x.strip() for x in body.splitlines() if x.strip() and not x.strip().startswith((".line", ".locals", ".prologue"))]
    const = re.compile(r"const(?:/4|/16) [vp]\d+, (-?0x[0-9a-f]+)")

    def val(tok: str) -> int:
        n = int(tok, 16)
        return 255 if n == -1 else n

    uart = can = None
    for i, ln in enumerate(lines):
        if ln.startswith("goto :goto_0") and uart is None:
            m = const.match(lines[i - 1])
            if m:
                uart = val(m.group(1))
        if ln.startswith(":cond_1") and can is None and i + 1 < len(lines):
            m = const.match(lines[i + 1])
            if m:
                can = val(m.group(1))
    values = {val(m.group(1)) for ln in lines if (m := const.match(ln))}
    if uart is None and can is not None and values == {1, 2, can}:
        uart = 1
    if uart is None and can is None and len(values - {1, 2}) == 1:
        uart = can = next(iter(values - {1, 2}))  # same id on both transports
    return uart, can


FLOATS = re.compile(r"# (-?[0-9.]+(?:e-?\d+)?)f?\s*$")


def frame_table(root: Path) -> list[dict]:
    """Per frame decoder: frame ids on both transports, the BikeData setters it calls and the scale constants it uses."""
    dirs = list(root.glob("smali*/com/bmw/connride/lin/serial/frames"))
    if not dirs:
        return []
    out: list[dict] = []
    for q in sorted(dirs[0].glob("*.smali")):
        if "$" in q.stem or q.stem in ("LinFrameReader",):
            continue
        text = q.read_text(encoding="utf-8", errors="replace")
        dec = _method(text, r" d\(Lcom/bmw/connride/lin/BikeData;BLcom/bmw/connride/lin/serial/K;\)V")
        sel = _method(text, r" b\(Lcom/bmw/connride/lin/serial/frames/LinFrameReader\$FrameMessageIdType;\)B")
        if not sel:
            continue
        uart, can = _frame_ids(sel)
        if not dec:
            out.append({"decoder": q.stem, "uart_id": uart, "can_id": can, "sets": [], "constants": [], "special": True})
            continue
        setters = []
        for name in re.findall(r"BikeData;->set(\w+)\(", dec):
            if name not in setters:
                setters.append(name)
        scales = []
        for ln in dec.splitlines():
            m = FLOATS.search(ln)
            if m and ("const" in ln):
                scales.append(m.group(1))
        out.append({"decoder": q.stem, "uart_id": uart, "can_id": can, "sets": setters, "constants": sorted(set(scales), key=scales.index)})
    return out


def frame_serial(payload: bytes) -> bytes:
    """Serial framing used by the mount link: DLE, payload, checksum, DLE, ETX.

    The checksum is the two's complement of the sum of the payload bytes, so that payload plus checksum
    sums to zero modulo 256.
    """
    checksum = (-sum(payload)) & 0xFF
    return bytes([0x10]) + payload + bytes([checksum, 0x10, 0x03])


def handshakes(root: Path) -> dict[str, dict]:
    hits = list(root.glob("smali*/com/bmw/connride/lin/serial/LinHandshake.smali"))
    if not hits:
        return {}
    text = hits[0].read_text(encoding="utf-8", errors="replace")
    arrays = [
        bytes(int(v, 16) & 0xFF for v in re.findall(r"(-?0x[0-9a-f]+)t", blk))
        for blk in re.findall(r"\.array-data 1\n(.*?)\.end array-data", text, re.S)
    ]
    bauds = re.findall(r"BaudRate;->(\w+):", text.split("<clinit>")[1]) if "<clinit>" in text else []
    names = re.findall(r'const-string [vp]\d+, "(ONE|TWO)"', text)
    out = {}
    for name, data, baud in zip(names, arrays, bauds, strict=False):
        out[name] = {"payload": data.hex(), "baud_rate": baud, "framed": frame_serial(data).hex()}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("apktool_dir", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/lin.json"))
    a = ap.parse_args()
    result: dict = {"enums": {}, "bike_data_enums": {}, "ble": {}, "serial": {}, "bluetooth_discovery": {}, "bike_data_json": {}, "frames": []}
    for rel, name in LIN_ENUMS.items():
        p = find(a.apktool_dir, rel)
        if p:
            result["enums"][name] = parse_kotlin_enum(p)
    for name in BIKE_DATA_ENUMS:
        p = find(a.apktool_dir, f"lin/BikeData${name}")
        if p:
            result["bike_data_enums"][name] = parse_kotlin_enum(p)
    for cls, gen in CRADLE_BLE.items():
        p = find(a.apktool_dir, f"feature/cradle/model/ble/{cls}")
        if p:
            result["ble"][gen] = UUID.findall(p.read_text(encoding="utf-8", errors="replace"))
    p = find(a.apktool_dir, "connectivity/bluetooth/b")
    if p:
        result["bluetooth_discovery"]["sdp_uuids"] = UUID.findall(p.read_text(encoding="utf-8", errors="replace"))
    paths: set[str] = set()
    for q in a.apktool_dir.glob("smali*/com/bmw/connride/lin/**/*.smali"):
        paths.update(re.findall(r'"(/dev/tty[A-Za-z0-9]+)"', q.read_text(encoding="utf-8", errors="replace")))
    result["serial"]["paths"] = sorted(paths)
    result["bike_data_json"] = bike_data_schema(a.apktool_dir)
    result["frames"] = frame_table(a.apktool_dir)
    result["serial"]["handshakes"] = handshakes(a.apktool_dir)
    result["serial"]["framing"] = {"start": "10", "end": "1003", "checksum": "two's complement of the payload sum"}
    if not any(result.values()):
        print("no LIN data found", file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: len(v) for k, v in result.items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
