import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = json.loads((ROOT / "data" / "myspin.json").read_text())


def test_generations_and_growth():
    sizes = [len(D["packets"][v]) for v in ("1.0", "1.1", "1.2", "2.0")]
    assert sizes == sorted(sizes) and sizes[0] == 3


def test_ids_shared_between_generations_keep_their_names():
    for a, b in (("1.1", "1.2"), ("1.2", "2.0")):
        for i, name in D["packets"][a].items():
            if i in D["packets"][b]:
                assert D["packets"][b][i] == name


def test_streaming_packets_only_in_2_0():
    for name in ("StreamControl", "VideoData", "OEMData", "ScreenRequest", "BinaryVehicleData"):
        assert name in D["packets"]["2.0"].values()
        assert all(name not in D["packets"][v].values() for v in ("1.0", "1.1", "1.2"))


def test_compression_bit_mask():
    assert D["compression"] == {"0": "None", "1": "JPEG", "2": "ZLIB", "4": "Uncompressed", "8": "H264", "15": "All"}


def test_head_unit_types_and_transports():
    assert D["ivi_types"][:2] == ["UNKNOWN", "NGI"] and "BRP" in D["ivi_types"]
    assert D["transports"]["NET"]["connect timeout"] == 30000 and D["transports"]["AOAP"]["buffer size"] == 16384


def test_spec_page_lists_every_packet_name():
    page = (ROOT / "spec" / "03-mySPIN.md").read_text()
    for table in D["packets"].values():
        for name in table.values():
            assert f"`{name}`" in page
