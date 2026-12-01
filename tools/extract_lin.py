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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("apktool_dir", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/lin.json"))
    a = ap.parse_args()
    result: dict = {"enums": {}, "bike_data_enums": {}, "ble": {}, "serial": {}, "bluetooth_discovery": {}, "bike_data_json": {}}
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
    if not any(result.values()):
        print("no LIN data found", file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: len(v) for k, v in result.items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
