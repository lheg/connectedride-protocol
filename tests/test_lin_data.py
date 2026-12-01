"""Sanity checks for the LIN / cradle tables."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIN = json.loads((ROOT / "data" / "lin.json").read_text())
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def test_baud_rates_ascend_and_are_standard():
    rates = [e["values"][1] for e in LIN["enums"]["BaudRate"]]
    assert rates == sorted(rates) == [2400, 9600, 19200, 57600, 115200, 230400, 460800, 921600]


def test_enumerations_have_contiguous_ordinals():
    for name in ("LinConnectionStatus", "MmcFocus", "MmcFocusPriority", "PassKeyResult", "BikeDataResetType"):
        assert [e["ordinal"] for e in LIN["enums"][name]] == list(range(len(LIN["enums"][name]))), name


def test_mmc_focus_names():
    assert [e["name"] for e in LIN["enums"]["MmcFocus"]] == ["MMC_FOCUS_NO_REQUEST", "MMC_FOCUS_NAVIGATOR", "MMC_FOCUS_INSTRUMENT_CLUSTER"]


def test_all_uuids_are_wellformed_and_the_two_cluster_uuids_are_byte_reversed():
    for gen in LIN["ble"].values():
        assert len(gen) == 7 and all(UUID.match(u) for u in gen)
    sdp = LIN["bluetooth_discovery"]["sdp_uuids"]
    assert all(UUID.match(u) for u in sdp)
    ice = "c707050e-efae-1449-3913-c191e5bb32dc"
    reversed_ = bytes.fromhex(ice.replace("-", ""))[::-1].hex()
    assert any(u.replace("-", "") == reversed_ for u in sdp)
    assert ice in sdp


def test_serial_path_and_bike_data_schema():
    assert LIN["serial"]["paths"] == ["/dev/ttyHS2"]
    fields = LIN["bike_data_json"]["BikeData"]
    assert len(fields) == 45 and len(set(fields)) == 45
    assert {"vehicleSpeed", "gear", "vin7", "btPin", "handlebarType"} <= set(fields)


def test_documented_bike_data_field_count_matches():
    text = (ROOT / "spec" / "06-lin-and-cradle.md").read_text()
    assert f"{len(LIN['bike_data_json']['BikeData'])} elements" in text
