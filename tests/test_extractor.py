"""Run the extractor on a tiny synthetic smali tree (no vendor files involved)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ENUM = """.class public final enum LConnectedRide/Mode;
.super Ljava/lang/Enum;

.method static constructor <clinit>()V
    .locals 3
    new-instance v0, LConnectedRide/Mode;
    const/4 v1, 0x0
    const/16 v2, 0xa
    const-string v3, "Low"
    invoke-direct {v0, v3, v1, v2}, LConnectedRide/Mode;-><init>(Ljava/lang/String;II)V
    new-instance v0, LConnectedRide/Mode;
    const/4 v1, 0x1
    const/16 v2, 0x14
    const-string v3, "High"
    invoke-direct {v0, v3, v1, v2}, LConnectedRide/Mode;-><init>(Ljava/lang/String;II)V
    return-void
.end method
"""

CLASS = """.class public LConnectedRide/Speed;
.super LIce/ObjectImpl;

.field private _limit:Z
.field private _unit:Z
.field private limit:I
.field public name:Ljava/lang/String;
.field private unit:LConnectedRide/Mode;

.method protected _iceWriteImpl(LIce/OutputStream;)V
    .locals 3
    iget-object v0, p0, LConnectedRide/Speed;->name:Ljava/lang/String;
    iget-boolean v0, p0, LConnectedRide/Speed;->_unit:Z
    if-eqz v0, :cond_0
    const/4 v0, 0x3
    sget-object v1, LIce/OptionalFormat;->Size:LIce/OptionalFormat;
    invoke-virtual {p1, v0, v1}, LIce/OutputStream;->U(ILIce/OptionalFormat;)Z
    iget-object v0, p0, LConnectedRide/Speed;->unit:LConnectedRide/Mode;
    :cond_0
    iget-boolean v0, p0, LConnectedRide/Speed;->_limit:Z
    if-eqz v0, :cond_1
    const/4 v0, 0x7
    sget-object v1, LIce/OptionalFormat;->F4:LIce/OptionalFormat;
    invoke-virtual {p1, v0, v1}, LIce/OutputStream;->U(ILIce/OptionalFormat;)Z
    iget v0, p0, LConnectedRide/Speed;->limit:I
    :cond_1
    return-void
.end method
"""


def run(tmp_path):
    d = tmp_path / "smali" / "ConnectedRide"
    d.mkdir(parents=True)
    (d / "Mode.smali").write_text(ENUM)
    (d / "Speed.smali").write_text(CLASS)
    out_ice, out_json = tmp_path / "o.ice", tmp_path / "o.json"
    subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "extract_slice.py"), str(tmp_path), "--out-slice", str(out_ice), "--out-json", str(out_json)], check=True)
    return out_ice.read_text(), {t["name"]: t for t in json.loads(out_json.read_text())}


def test_enum_uses_wire_value_not_ordinal(tmp_path):
    ice, model = run(tmp_path)
    assert model["Mode"]["values"] == [["Low", 10], ["High", 20]]
    assert "enum Mode { Low = 10, High = 20 };" in ice


def test_class_members_in_wire_order_with_optional_tags(tmp_path):
    ice, model = run(tmp_path)
    members = [(m["name"], m["optional"]) for m in model["Speed"]["members"]]
    assert members == [("name", None), ("unit", 3), ("limit", 7)]
    assert "optional(3) Mode unit;" in ice and "optional(7) int limit;" in ice
