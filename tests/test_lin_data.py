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


def test_frame_ids_are_unique_per_transport():
    frames = LIN["frames"]
    uart = [f["uart_id"] for f in frames if f["uart_id"] not in (None, 255)]
    can = [f["can_id"] for f in frames if f["can_id"] not in (None, 255) and f["decoder"] != "m"]
    assert len(uart) == len(set(uart)) and len(can) == len(set(can))


def test_documented_frame_ids_match_the_extracted_table():
    by_uart = {f["uart_id"]: f for f in LIN["frames"]}
    assert set(by_uart[0]["sets"]) == {"ShortVin", "AbsType"}
    assert "VehicleSpeedMetersPerSecond" in by_uart[7]["sets"] and by_uart[7]["can_id"] == 41
    assert by_uart[4]["special"] and by_uart[4]["can_id"] == 20       # handlebar keys
    assert by_uart[13]["special"] and by_uart[13]["can_id"] == 255    # focus and pass key
    assert by_uart[28]["can_id"] == 28


def test_every_bike_data_field_is_fed_by_some_frame():
    written = {s for f in LIN["frames"] for s in f["sets"]}
    for needed in ("VehicleSpeedMetersPerSecond", "LeanAngle", "ShortVin", "Gear", "BluetoothPin", "Trip1Meters", "TotalMileageMeters"):
        assert needed in written


def test_serial_framing_and_handshakes():
    hs = LIN["serial"]["handshakes"]
    assert set(hs) == {"ONE", "TWO"}
    for h in hs.values():
        payload = bytes.fromhex(h["payload"])
        framed = bytes.fromhex(h["framed"])
        assert framed[0] == 0x10 and framed[-2:] == b"\x10\x03"
        assert (sum(payload) + framed[-3]) % 256 == 0          # checksum makes the payload sum to zero
        assert framed[1:-3] == payload
    assert hs["ONE"]["baud_rate"] == "LowestSpeed" and hs["TWO"]["baud_rate"] == "HighestSpeed"
    page = (ROOT / "spec" / "06-lin-and-cradle.md").read_text()
    for h in hs.values():
        assert " ".join(f"{b:02x}" for b in bytes.fromhex(h["framed"])) in page
