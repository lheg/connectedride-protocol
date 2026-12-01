#!/usr/bin/env python3
"""Extract the mySPIN packet vocabulary and capability constants from an apktool-decoded APK into data/myspin.json.

Reads only names and numeric constants: the per-version packet-type-to-name helpers (`PacketUtilV*.pts`), the
head-unit type enumeration, and the compression bit mask names. No logic is copied.

Usage: extract_myspin.py <apktool-output-dir> [--out FILE]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

VERSIONS = {"v10x": "1.0", "v11x": "1.1", "v12x": "1.2", "v20x": "2.0"}


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def method(text: str, sig: str) -> str:
    m = re.search(r"^\.method [^\n]*" + sig + r"[^\n]*\n(.*?)^\.end method", text, re.S | re.M)
    return m.group(1) if m else ""


def packet_names(path: Path) -> dict[int, str]:
    """id -> name from the `pts(int)` helper, a switch from packet type to a label."""
    body = method(read(path), r"pts\(I\)Ljava/lang/String;")
    sw = re.search(r"\.(sparse|packed)-switch(?: (-?0x[0-9a-f]+))?\n(.*?)\.end (?:sparse|packed)-switch", body, re.S)
    if not sw:
        return {}
    cases: dict[str, int] = {}
    if sw.group(1) == "sparse":
        for key, label in re.findall(r"(-?0x[0-9a-f]+) -> (:\w+)", sw.group(3)):
            cases[label] = int(key, 16)
    else:
        base = int(sw.group(2), 16) if sw.group(2) else 0
        for i, label in enumerate(re.findall(r"(:\w+)", sw.group(3))):
            cases[label] = base + i
    out: dict[int, str] = {}
    for label, key in cases.items():
        m = re.search(re.escape(label) + r'\s*\n(?:\s*\.line \d+\n)?\s*const-string [vp]\d+, "([^"]+)"', body)
        if m:
            out[key] = m.group(1)
    return dict(sorted(out.items()))


def enum_names(path: Path) -> list[str]:
    body = method(read(path), r"<clinit>\(\)V")
    return re.findall(r'const-string [vp]\d+, "([A-Z0-9_]+)"', body)


def compression_names(path: Path) -> dict[int, str]:
    """Compression bit mask: the helper compares the value against 0,1,2,4,8,0xf and returns a name."""
    text = read(path)
    for m in re.finditer(r"^\.method [^\n]*\(I\)Ljava/lang/String;\n(.*?)^\.end method", text, re.S | re.M):
        body = m.group(1)
        if '"H264"' not in body:
            continue
        lines = [x.strip() for x in body.splitlines() if x.strip() and not x.strip().startswith(".")]
        regs: dict[str, int] = {}
        branch: dict[str, int] = {}
        for ln in lines:
            mc = re.match(r"const(?:/4|/16) ([vp]\d+), (0x[0-9a-f]+)", ln)
            if mc:
                regs[mc.group(1)] = int(mc.group(2), 16)
            mi = re.match(r"if-eq p0, ([vp]\d+), (:\w+)", ln)
            if mi and mi.group(1) in regs:
                branch[mi.group(2)] = regs[mi.group(1)]
            mz = re.match(r"if-eqz p0, (:\w+)", ln)
            if mz:
                branch[mz.group(1)] = 0
        names: dict[int, str] = {}
        for label, value in branch.items():
            mm = re.search(re.escape(label) + r'\s*\n(?:\s*\.line \d+\n)?\s*const-string [vp]\d+, "([^"]+)"', body)
            if mm:
                names[value] = mm.group(1)
        return dict(sorted(names.items()))
    return {}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("apktool_dir", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/myspin.json"))
    a = ap.parse_args()
    base = next(iter(a.apktool_dir.glob("smali*/com/bosch/myspin/serverimpl/management")), None)
    if base is None:
        print("mySPIN server implementation not found", file=sys.stderr)
        return 1
    result: dict = {"packets": {}, "transports": {}, "ivi_types": [], "compression": {}}
    for d, ver in VERSIONS.items():
        p = next(iter(base.glob(f"{d}/PacketUtil*.smali")), None)
        if p:
            result["packets"][ver] = {str(k): v for k, v in packet_names(p).items()}
    ivi = next(iter((base.parent / "connection" / "connector").glob("IviType.smali")), None)
    if ivi:
        result["ivi_types"] = enum_names(ivi)
    cd = next(iter(base.glob("v20x/ClientDataV20x.smali")), None)
    if cd:
        result["compression"] = {str(k): v for k, v in compression_names(cd).items()}
    for name, cls, key in (("NET", "NetworkConnector", "connect timeout"), ("AOAP", "AccessoryConnector", "buffer size")):
        p = next(iter((base.parent / "connection" / "connector").glob(f"{cls}.smali")), None)
        if p:
            consts = [int(x, 16) for x in re.findall(r"const(?:/16)? [vp]\d+, (0x[0-9a-f]{4,})", read(p))]
            result["transports"][name] = {"class": cls, key: consts[0] if consts else None}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: len(v) for k, v in result.items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
