"""The hand-written enums in the library must match the extracted model, and the Slice file must be well formed."""
import json
import re
from pathlib import Path

from connectedride import myspin_ice as m

ROOT = Path(__file__).resolve().parent.parent
MODEL = {t["name"]: t for t in json.loads((ROOT / "data" / "model.json").read_text())}


def values(name):
    return {n: v for n, v in MODEL[name]["values"]}


def test_message_id_matches_model():
    assert {k.name: int(k) for k in m.MessageID} == values("MessageID")


def test_wlan_state_enums_match_model():
    assert {k.name: int(k) for k in m.CltWlanState} == values("cltWlanState")
    assert {k.name: int(k) for k in m.PhWlanState} == values("phWlanState")


def test_focus_and_myspin_state_match_model():
    assert {k.name: int(k) for k in m.MmcFocusRequest} == values("MmcFocusRequest")
    assert {k.name: int(k) for k in m.PhMySpinState} == values("phMySpinState")


def test_error_enums_match_model_by_value():
    assert [int(k) for k in m.WlanError] == sorted(values("cltWlanError").values())
    assert [int(k) for k in m.WlanError] == sorted(values("phWlanError").values())


def test_envelope_members_match_model_order():
    names = [x["name"] for x in MODEL["MySpinICEmsg"]["members"]]
    assert names == ["msgId", "sessionId", "val0", "val1", "val2", "val3", "val4", "str0", "str1", "str2", "str3", "str4"]


BUILTIN = {"bool", "byte", "short", "int", "long", "float", "double", "string", "void", "Object", "Identity"}


def test_slice_braces_balance_and_names_declared_before_use():
    text = (ROOT / "slice" / "ConnectedRide.ice").read_text()
    body = re.sub(r"//[^\n]*", "", text)
    assert body.count("{") == body.count("}")
    declared = set(BUILTIN) | {"Ice::Identity"}
    decl = re.compile(r"^\s*(?:enum|struct|exception|class|interface|sequence<[^>]+>|dictionary<[^>]+>)\s+(\w+)", re.M)
    use = re.compile(r"\b([A-Za-z_]\w*)\*?\s+\w+\s*[;,)]")
    for line in body.splitlines():
        stripped = line.strip()
        m_decl = decl.match(line)
        if m_decl:
            declared.add(m_decl.group(1))
            if stripped.startswith(("enum", "sequence", "dictionary")):
                continue
            ext = re.search(r"extends\s+([\w, ]+)\{", stripped + "{")
            if ext:
                for b in [x.strip() for x in ext.group(1).split(",") if x.strip()]:
                    assert b in declared, f"base {b} used before declaration: {stripped}"
            continue
        for t in use.findall(stripped):
            if t in ("optional", "idempotent", "throws", "module", "include"):
                continue
            assert t in declared, f"type {t} used before declaration: {stripped}"


def test_messages_json_lists_every_message_id_once():
    data = json.loads((ROOT / "data" / "messages.json").read_text())
    assert [(x["id"], x["name"]) for x in data["messages"]] == [(int(k), k.name) for k in m.MessageID]
    for x in data["messages"]:
        assert x["evidence"], f"{x['name']} has no evidence tag"


def test_documented_type_counts_match_the_model():
    kinds = {}
    for t in MODEL.values():
        kinds[t["kind"]] = kinds.get(t["kind"], 0) + 1
    expected = f"{kinds['interface']} interfaces, {kinds['enum']} enumerations, {kinds['class']} classes, {kinds['struct']} structs, {kinds['exception']} exceptions"
    assert expected in (ROOT / "README.md").read_text()
    status = (ROOT / "spec" / "status.md").read_text()
    assert f"{kinds['interface']} interfaces, {kinds['enum']} enums, {kinds['class']} classes, {kinds['struct']} structs, {kinds['exception']} exceptions" in status


def test_sixty_data_leaves():
    tree = {"MotorbikeDataSystem", "MotorbikeDataEnergy", "MotorbikeDataRiding", "MotorbikeDataSensors"}
    assert sum(len(MODEL[n]["members"]) for n in tree) == 60


def test_no_unresolved_operations_remain():
    text = (ROOT / "slice" / "ConnectedRide.ice").read_text()
    assert "UNRESOLVED" not in text and "(?)" not in text and "unmapped" not in text
