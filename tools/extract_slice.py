#!/usr/bin/env python3
"""Rebuild the ConnectedRide Ice (Slice) interface description from an apktool-decoded APK.

Input : a directory produced by `apktool d <BMW Motorrad Connected APK>` (smali, smali_classes2, ...)
Output: slice/ConnectedRide.ice  and  data/model.json

The generated Ice stubs in the app are plain data: enum constants and ordinals, struct and class
members, proxy operations with their parameter and return types, and exception declarations. This
script reads only those declarations. No application logic is copied. Run it against your own copy of
the app; the app itself is not part of this repository.

Usage: extract_slice.py <apktool-output-dir> [--out-slice FILE] [--out-json FILE]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

NS = "ConnectedRide"
PRIM = {"Z": "bool", "B": "byte", "S": "short", "I": "int", "J": "long", "F": "float", "D": "double"}
BOXED = {
    "java/lang/Boolean": "bool", "java/lang/Byte": "byte", "java/lang/Short": "short",
    "java/lang/Integer": "int", "java/lang/Long": "long", "java/lang/Float": "float",
    "java/lang/Double": "double", "java/lang/String": "string",
}
PROXY: dict[str, str] = {}    # obfuscated proxy interface name -> Slice interface name
HOLDERS: dict[str, str] = {}  # obfuscated out-parameter holder class -> wrapped Slice type
OP_SKIP = re.compile(r"^(begin_|end_|_iceI_|ice_|checkedCast|uncheckedCast|read$|write$|<)")


def find_files(root: Path) -> dict[str, Path]:
    """Map simple class name -> smali path for every class in the ConnectedRide package."""
    out: dict[str, Path] = {}
    for p in root.glob(f"smali*/{NS}/*.smali"):
        out[p.stem] = p
    return out


def desc_to_slice(desc: str, seqs: set[str]) -> str:
    """Convert a JVM type descriptor to a Slice type name."""
    dims = 0
    while desc.startswith("["):
        dims += 1
        desc = desc[1:]
    if desc in PRIM:
        base = PRIM[desc]
    elif desc.startswith("L") and desc.endswith(";"):
        cls = desc[1:-1]
        if cls == "java/lang/String":
            base = "string"
        elif cls in BOXED:
            base = BOXED[cls]
        elif cls == "Ice/Identity":
            base = "Ice::Identity"
        elif cls == "Ice/i0":
            base = "optional(?) int"
        elif cls == "Ice/j":
            base = "optional(?) bool"
        elif cls == "Ice/I0":
            base = "optional(?) /*unknown*/ Object"
        elif cls.startswith(NS + "/"):
            simple = cls.split("/", 1)[1]
            if simple in PROXY:
                base = PROXY[simple] + "*"
            elif simple in HOLDERS:
                base = "out " + HOLDERS[simple]
            else:
                base = simple
        elif cls.startswith("java/util/"):
            base = "/*unmapped:" + cls + "*/ Object"
        else:
            base = "/*unmapped:" + cls + "*/ Object"
    else:
        base = "/*unmapped:" + desc + "*/ Object"
    for _ in range(dims):
        name = base.replace(" ", "").replace("/*", "").replace("*/", "").replace(":", "_").replace("/", "_") + "Seq"
        if base == "byte":
            name = "ByteSeq"
        elif base == "string":
            name = "StringSeq"
        seqs.add(f"{base}|{name}")
        base = name
    return base


def split_params(sig: str) -> list[str]:
    """Split a JVM parameter list like `[BLConnectedRide/X;I` into descriptors."""
    out, i = [], 0
    while i < len(sig):
        j = i
        while sig[j] == "[":
            j += 1
        if sig[j] == "L":
            j = sig.index(";", j)
        out.append(sig[i:j + 1])
        i = j + 1
    return out


RE_FIELD = re.compile(r"^\.field (?P<mods>(?:\w+ )*)(?P<name>[\w$]+):(?P<desc>\S+)")
RE_CLASS = re.compile(r"^\.class (?P<mods>(?:\w+ )*)L(?P<name>[^;]+);", re.M)
RE_SUPER = re.compile(r"^\.super L(?P<name>[^;]+);", re.M)
RE_IMPL = re.compile(r"^\.implements L(?P<name>[^;]+);")
RE_CONST = re.compile(r"const(?:/4|/16|/high16)? (v\d+), (-?0x[0-9a-f]+|-?\d+)")
RE_STR = re.compile(r'const-string (v\d+), "((?:[^"\\]|\\.)*)"')
RE_INIT_ENUM = re.compile(
    r'const-string (v\d+), "(\w+)"\s+const(?:/4|/16)? (v\d+), (-?0x[0-9a-f]+|-?\d+)\s+'
    r"invoke-direct \{[^}]*\}, L" + NS + r"/(\w+);-><init>\(Ljava/lang/String;II\)V"
)


def parse_int(tok: str) -> int:
    return int(tok, 16) if "x" in tok else int(tok)


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def method_body(text: str, header_regex: str) -> str:
    m = re.search(r"^\.method [^\n]*" + header_regex + r"[^\n]*\n(.*?)^\.end method", text, re.S | re.M)
    return m.group(1) if m else ""


def parse_enum(name: str, text: str) -> dict:
    """Enumerators and their wire values.

    Each enumerator is built as <init>(String name, int ordinal, int wireValue). The registers are
    tracked through the static initializer so that either argument order the compiler produced works.
    The Ice encoding of an enum is the wire value (the `_value` field), not the ordinal.
    """
    body = method_body(text, r"<clinit>\(\)V")
    regs_i: dict[str, int] = {}
    regs_s: dict[str, str] = {}
    consts: list[tuple[str, int]] = []
    init = re.compile(r"invoke-direct \{[vp]\d+, ([vp]\d+), ([vp]\d+), ([vp]\d+)\}, L" + NS + "/" + re.escape(name) + r";-><init>\(Ljava/lang/String;II\)V")
    for raw in body.splitlines():
        line = raw.strip()
        ms = re.match(r'const-string ([vp]\d+), "((?:[^"\\]|\\.)*)"', line)
        if ms:
            regs_s[ms.group(1)] = ms.group(2)
            continue
        mc = re.match(r"const(?:/4|/16|/high16)? ([vp]\d+), (-?0x[0-9a-f]+|-?\d+)", line)
        if mc:
            regs_i[mc.group(1)] = parse_int(mc.group(2))
            continue
        mi = init.match(line)
        if mi and mi.group(1) in regs_s and mi.group(3) in regs_i:
            consts.append((regs_s[mi.group(1)], regs_i[mi.group(3)]))
    return {"kind": "enum", "name": name, "values": consts}


def parse_members(text: str, body: str, owner: str) -> list[dict]:
    """Members in wire order, with optional tags, from a write routine body."""
    fields: dict[str, str] = {}
    for line in text.splitlines():
        m = RE_FIELD.match(line)
        if m and "static" not in m.group("mods"):
            fields[m.group("name")] = m.group("desc")
    regs: dict[str, int] = {}
    members: list[dict] = []
    seen: set[str] = set()
    guard: str | None = None  # optional-presence flag currently pending
    for raw in body.splitlines():
        line = raw.strip()
        mc = RE_CONST.match(line)
        if mc:
            regs[mc.group(1)] = parse_int(mc.group(2))
            continue
        mg = re.match(r"iget-boolean ([vp]\d+), p0, L" + re.escape(NS + "/" + owner) + r";->_(\w+):Z", line)
        if mg and ("_" + mg.group(2)) in fields:
            guard = mg.group(2)
            continue
        mo = re.match(r"invoke-virtual \{p1, (v\d+), v\d+\}, LIce/OutputStream;->\w+\(ILIce/OptionalFormat;\)Z", line)
        if mo and guard and mo.group(1) in regs:
            tag = regs[mo.group(1)]
            if guard in fields and guard not in seen:
                members.append({"name": guard, "type": desc_to_slice(fields[guard], set()), "desc": fields[guard], "optional": tag})
                seen.add(guard)
            guard = None
            continue
        mf = re.match(r"i(?:get|get-object|get-boolean|get-wide|get-byte|get-short)\s+[vp]\d+, p0, L" + re.escape(NS + "/" + owner) + r";->(\w+):(\S+)", line)
        if mf:
            n, d = mf.group(1), mf.group(2)
            if not n.startswith("_") and n in fields and n not in seen and guard is None:
                members.append({"name": n, "type": desc_to_slice(d, set()), "desc": d, "optional": None})
                seen.add(n)
    return members


def parse_type(name: str, text: str) -> dict | None:
    cm = RE_CLASS.search(text)
    sm = RE_SUPER.search(text)
    if not cm or not sm:
        return None
    sup = sm.group("name")
    mods = cm.group("mods")
    if "enum" in mods or sup == "java/lang/Enum":
        return parse_enum(name, text)
    if sup.startswith("Ice/ObjectPrxHelperBase"):
        return None
    if sup in ("Ice/UserException",) or sup.startswith(NS + "/") and name.endswith("Exception"):
        body = method_body(text, r"_writeImpl\(")
        members = parse_members(text, body, name) if body else []
        base = sup.split("/", 1)[1] if sup.startswith(NS + "/") else None
        return {"kind": "exception", "name": name, "extends": base, "members": members}
    if sup == "java/lang/Object":
        body = method_body(text, r"ice_writeMembers\(")
        if body:
            return {"kind": "struct", "name": name, "members": parse_members(text, body, name)}
        return None
    if sup in ("Ice/ObjectImpl",) or sup.startswith(NS + "/"):
        body = method_body(text, r"_iceWriteImpl\(")
        members = parse_members(text, body, name) if body else []
        base = sup.split("/", 1)[1] if sup.startswith(NS + "/") else None
        return {"kind": "class", "name": name, "extends": base, "members": members}
    return None


# Operations whose argument layout was read from the generated server-side skeleton (`_iceD_<op>`),
# which unmarshals the request and marshals the reply, instead of from the proxy. The proxy only shows
# opaque wrapper types for these. Each entry says what the skeleton does; see PROVENANCE.md.
#   createHMISession : reads Identity, string, ByteSeq; writes the proxy, then a Locale (an out parameter).
#   findMenuItem     : writes an optional int, tag 1.
#   activateMenuItem : reads ByteSeq, int; writes an optional class instance (tag 1) and an optional
#                      dictionary<int, class instance> (tag 2, FSize format).
#   simulatePosition : reads float, float, then an optional GpsPosition (tag 1, FSize format).
SKELETON_RESOLVED: dict[tuple[str, str], dict] = {
    ("SessionFactory_Vehicle", "createHMISession"): {"params": [None, None, None, "out Locale"]},
    ("RemoteHMI_App", "findMenuItem"): {"returns": "optional(1) int"},
    ("RemoteHMI_App", "activateMenuItem"): {"params": [None, None, "out optional(2) IntObjectDict"], "returns": "optional(1) Object"},
    ("Debug_App", "simulatePosition"): {"params": ["optional(1) GpsPosition", None, None]},
}
EXTRA_DECLS = ["    dictionary<int, Object> IntObjectDict;"]


def apply_skeleton_resolutions(types: dict[str, dict]) -> None:
    for (iface, op), fix in SKELETON_RESOLVED.items():
        t = types.get(iface)
        if not t:
            continue
        for o in t["ops"]:
            if o["name"] != op:
                continue
            for i, ty in enumerate(fix.get("params", [])):
                if ty is not None:
                    o["params"][i]["type"] = ty
            if "returns" in fix:
                o["returns"] = fix["returns"]
            o["resolved_from"] = "skeleton"


def optional_tags(body: str, stream: str, method: str = "") -> list[int]:
    """Optional-member tags marshalled in a body, in order of appearance.

    Output: `writeOptional(tag, wrapper)` is invoked as OutputStream.<m>(I L<wrapper>;)V or
    OutputStream.<m>(I OptionalFormat)Z; input: InputStream.<m>(I)L<wrapper>; or (I OptionalFormat)Z.
    """
    regs: dict[str, int] = {}
    tags: list[int] = []
    reg = r"[vp]\d+"
    if stream == "OutputStream":
        pats = [
            re.compile(r"invoke-virtual \{" + reg + r", (" + reg + r"), " + reg + r"\}, LIce/OutputStream;->\w+\(IL[\w/]+;\)V"),
            re.compile(r"invoke-virtual \{" + reg + r", (" + reg + r"), " + reg + r"\}, LIce/OutputStream;->\w+\(ILIce/OptionalFormat;\)Z"),
        ]
    else:
        pats = [
            re.compile(r"invoke-virtual \{" + reg + r", (" + reg + r")\}, LIce/InputStream;->\w+\(I\)L[\w/]+;"),
            re.compile(r"invoke-virtual \{" + reg + r", (" + reg + r"), " + reg + r"\}, LIce/InputStream;->\w+\(ILIce/OptionalFormat;\)Z"),
        ]
    const = re.compile(r"const(?:/4|/16|/high16)? (" + reg + r"), (-?0x[0-9a-f]+|-?\d+)")
    for raw in body.splitlines():
        line = raw.strip()
        mc = const.match(line)
        if mc:
            regs[mc.group(1)] = parse_int(mc.group(2))
            continue
        for pt in pats:
            m = pt.match(line)
            if m and m.group(1) in regs:
                tags.append(regs[m.group(1)])
                break
    return tags


def parse_proxy(name: str, text: str, impl_map: dict[str, str]) -> dict:
    iface = name[: -len("PrxHelper")]
    ids = re.findall(r'const-string v\d+, "(::[\w:]+)"', method_body(text, r"<clinit>\(\)V"))
    ops: OrderedDict[str, dict] = OrderedDict()
    for m in re.finditer(r"^\.method public (?:final )?(\w+)\(([^)]*)\)(\S+)\n(.*?)^\.end method", text, re.S | re.M):
        mname, params, ret, body = m.groups()
        if OP_SKIP.match(mname):
            continue
        plist = split_params(params)
        if plist and plist[-1] == "Ljava/util/Map;":
            continue
        throws = re.findall(r"L" + NS + r"/(\w+);", " ".join(re.findall(r"Ldalvik/annotation/Throws;\s+value = \{([^}]*)\}", body)))
        ops[mname] = {
            "name": mname.lstrip("_"),
            "params": [{"desc": d, "type": desc_to_slice(d, set())} for d in plist],
            "returns_desc": ret,
            "returns": "void" if ret == "V" else desc_to_slice(ret, set()),
            "throws": sorted(set(throws)),
        }
    for om in ops:
        bodies = [m.group(1) for m in re.finditer(r"^\.method [^\n]*_iceI_begin_" + re.escape(om) + r"\(.*?\n(.*?)^\.end method", text, re.S | re.M)]
        ops[om]["idempotent"] = any("OperationMode;->Idempotent" in b for b in bodies)
        optp = [i for i, pr in enumerate(ops[om]["params"]) if pr["type"].startswith("optional(?)")]
        if optp:
            tags: list[int] = []
            for b in bodies:
                t = optional_tags(b, "OutputStream", r"\w+")
                if t:
                    tags = t
                    break
            if len(tags) == len(optp):
                for i, tg in zip(optp, tags, strict=True):
                    ops[om]["params"][i]["type"] = ops[om]["params"][i]["type"].replace("optional(?)", f"optional({tg})")
        if ops[om]["returns"].startswith("optional(?)"):
            cb = method_body(text, r"_iceI_" + re.escape(om) + r"_completed\(")
            rt = optional_tags(cb, "InputStream", r"\w+")
            if len(rt) == 1:
                ops[om]["returns"] = ops[om]["returns"].replace("optional(?)", f"optional({rt[0]})")
    # parents: ids[0] is this interface; remaining ::ConnectedRide:: ids are bases
    own = "::" + NS + "::" + iface
    bases = sorted(i.split("::")[-1] for i in ids if i.startswith("::" + NS + "::") and i != own)
    return {"kind": "interface", "name": iface, "type_id": own if own in ids else None, "bases": bases, "ops": list(ops.values())}


def build_tables(files: dict[str, Path]) -> None:
    """Resolve obfuscated proxy interfaces and out-parameter holders before types are converted."""
    for n, p in files.items():
        if n.endswith("PrxHelper") and "$" not in n and ("_" + n[: -len("PrxHelper")] + "Disp") in files:
            m = re.search(r"^\.implements L" + NS + r"/(\w+);", read(p), re.M)
            if m:
                PROXY[m.group(1)] = n[: -len("PrxHelper")]
    for n, p in files.items():
        if "$" in n or len(n) > 3:
            continue
        t = read(p)
        if re.search(r"^\.super LIce/d0;", t, re.M):
            m = re.search(r"^\.method public constructor <init>\((\S+?)\)V", "\n".join(
                ln for ln in t.splitlines() if ln.startswith(".method public constructor <init>(L" + NS)), re.M)
            if m:
                HOLDERS[n] = desc_to_slice(m.group(1), set())


def drop_inherited(types: dict[str, dict]) -> None:
    """A derived proxy helper also exposes inherited operations; keep each operation on its declaring interface."""
    def inherited(name: str, seen: set[str]) -> set[str]:
        out: set[str] = set()
        for b in types.get(name, {}).get("bases", []):
            if b in types and b not in seen:
                seen.add(b)
                out |= {o["name"] for o in types[b]["ops"]} | inherited(b, seen)
        return out
    for n, t in types.items():
        if t["kind"] == "interface":
            inh = inherited(n, {n})
            t["ops"] = [o for o in t["ops"] if o["name"] not in inh]


def deps_of(t: dict) -> set[str]:
    """Names of types a definition needs declared before it (member and base types)."""
    out: set[str] = set()
    def grab(slice_type: str) -> None:
        base = slice_type.replace("optional(?)", "").strip()
        base = re.sub(r"^optional\(\d+\)\s*", "", base).rstrip("*").strip()
        if base and re.match(r"^[A-Za-z_]\w*$", base):
            out.add(base)
    if t["kind"] == "sequence":
        grab(t["elem"])
    if t["kind"] in ("struct", "class", "exception"):
        for m in t["members"]:
            grab(m["type"])
    if t.get("extends"):
        out.add(t["extends"])
    if t["kind"] == "interface":
        for b in t["bases"]:
            out.add(b)
    return out


def toposort(items: list[dict], known: set[str]) -> list[dict]:
    """Order definitions so each appears after the types it uses (alphabetical otherwise)."""
    by_name = {t["name"]: t for t in items}
    done: list[dict] = []
    seen: set[str] = set()
    def visit(n: str, stack: tuple[str, ...] = ()) -> None:
        if n in seen or n not in by_name or n in stack:
            return
        for d in sorted(deps_of(by_name[n]) & set(by_name)):
            visit(d, stack + (n,))
        seen.add(n)
        done.append(by_name[n])
    for n in sorted(by_name):
        visit(n)
    return done


def emit_slice(types: dict[str, dict]) -> str:
    seqs: set[str] = set()
    for t in types.values():
        if t["kind"] in ("struct", "class", "exception"):
            for m in t["members"]:
                desc_to_slice(m["desc"], seqs)
        if t["kind"] == "interface":
            for o in t["ops"]:
                for p in o["params"]:
                    desc_to_slice(p["desc"], seqs)
                if o["returns_desc"] != "V":
                    desc_to_slice(o["returns_desc"], seqs)
    lines = [
        "// ConnectedRide Ice interface, reconstructed from the declarations in the BMW Motorrad Connected app.",
        "// Generated by tools/extract_slice.py. Unofficial; see PROVENANCE.md for what each element rests on.",
        "// Parameter names are not present in the app and are synthesised (p0, p1, ...).",
        "",
        "#include <Ice/Identity.ice>",
        "",
        f"module {NS}",
        "{",
    ]
    def of(k: str) -> list[dict]:
        return [t for t in types.values() if t["kind"] == k]

    for t in sorted(of("enum"), key=lambda x: x["name"]):
        lines += render(t)
    lines.append("")
    for t in sorted(of("class") + of("interface"), key=lambda x: x["name"]):
        lines.append(f"    {'interface' if t['kind'] == 'interface' else 'class'} {t['name']};")
    lines.append("")
    seq_items = [{"kind": "sequence", "name": s.split("|")[1], "elem": s.split("|")[0]} for s in sorted(seqs)]
    seen_seq: set[str] = set()
    for t in toposort(of("struct") + [x for x in seq_items if not (x["name"] in seen_seq or seen_seq.add(x["name"]))], set(types)):
        lines += render(t)
        lines.append("")
    lines += EXTRA_DECLS
    lines.append("")
    for t in toposort(of("exception"), set(types)):
        lines += render(t)
        lines.append("")
    for t in toposort(of("class"), set(types)):
        lines += render(t)
        lines.append("")
    for t in toposort(of("interface"), set(types)):
        lines += render(t)
        lines.append("")
    lines.append("};")
    text = "\n".join(lines) + "\n"
    if "UNRESOLVED" in text:
        text = text.replace("\n\n#include", "\n// Lines starting with UNRESOLVED are operations whose optional-argument tag could not be recovered.\n\n#include", 1)
    return text


def render(t: dict) -> list[str]:
    k = t["kind"]
    if k == "sequence":
        return [f"    sequence<{t['elem']}> {t['name']};"]
    if k == "enum":
        vs = ", ".join(f"{n} = {v}" for n, v in sorted(t["values"], key=lambda x: x[1]))
        return [f"    enum {t['name']} {{ {vs} }};"]
    if k in ("struct",):
        body = [f"        {m['type']} {m['name']};" for m in t["members"]]
        return [f"    struct {t['name']} {{"] + body + ["    };"]
    if k == "exception":
        ext = f" extends {t['extends']}" if t.get("extends") else ""
        body = [f"        {m['type']} {m['name']};" for m in t["members"]]
        return [f"    exception {t['name']}{ext} {{"] + body + ["    };"]
    if k == "class":
        ext = f" extends {t['extends']}" if t.get("extends") else ""
        body = []
        for m in t["members"]:
            tag = f"optional({m['optional']}) " if m["optional"] is not None else ""
            body.append(f"        {tag}{m['type']} {m['name']};")
        return [f"    class {t['name']}{ext} {{"] + body + ["    };"]
    if k == "interface":
        ext = f" extends {', '.join(t['bases'])}" if t["bases"] else ""
        body = []
        for o in t["ops"]:
            args = ", ".join(f"{p['type']} p{i}" for i, p in enumerate(o["params"]))
            idem = "idempotent " if o.get("idempotent") else ""
            thr = f" throws {', '.join(o['throws'])}" if o["throws"] else ""
            line = f"{idem}{o['returns']} {o['name']}({args}){thr};"
            if "(?)" in line or "unmapped" in line or "unknown" in line:
                body.append(f"        // UNRESOLVED (optional tag not recovered): {line}")
            else:
                body.append(f"        {line}")
        return [f"    interface {t['name']}{ext} {{"] + body + ["    };"]
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("apktool_dir", type=Path)
    ap.add_argument("--out-slice", type=Path, default=Path("slice/ConnectedRide.ice"))
    ap.add_argument("--out-json", type=Path, default=Path("data/model.json"))
    a = ap.parse_args()

    files = find_files(a.apktool_dir)
    if not files:
        print(f"no {NS}/ smali found under {a.apktool_dir}", file=sys.stderr)
        return 1
    build_tables(files)
    texts = {n: read(p) for n, p in files.items() if "$" not in n}
    types: dict[str, dict] = {}
    impl_map: dict[str, str] = {}
    for n, t in texts.items():
        if n.endswith("PrxHelper"):
            if ("_" + n[: -len("PrxHelper")] + "Disp") not in files:
                continue  # proxy helper of a class or value type, not an interface
            pr = parse_proxy(n, t, impl_map)
            types[pr["name"]] = pr
        elif n not in PROXY and n not in HOLDERS and not n.startswith("_"):
            parsed = parse_type(n, t)
            if parsed:
                types[parsed["name"]] = parsed
    drop_inherited(types)
    apply_skeleton_resolutions(types)
    a.out_slice.parent.mkdir(parents=True, exist_ok=True)
    a.out_json.parent.mkdir(parents=True, exist_ok=True)
    a.out_slice.write_text(emit_slice(types))
    a.out_json.write_text(json.dumps(sorted(types.values(), key=lambda x: (x["kind"], x["name"])), indent=2) + "\n")
    kinds: dict[str, int] = {}
    for t in types.values():
        kinds[t["kind"]] = kinds.get(t["kind"], 0) + 1
    print(json.dumps(kinds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
