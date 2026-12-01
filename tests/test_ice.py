import pytest

from connectedride import ice


def test_size_encoding_small_and_large():
    assert ice.Writer().size(0).bytes() == b"\x00"
    assert ice.Writer().size(254).bytes() == b"\xfe"
    assert ice.Writer().size(255).bytes() == b"\xff\xff\x00\x00\x00"
    assert ice.Reader(b"\xff\x00\x01\x00\x00").size() == 256


def test_string_roundtrip_utf8():
    w = ice.Writer().string("Wi-Fi Direct äö")
    assert ice.Reader(w.bytes()).string() == "Wi-Fi Direct äö"


def test_long_is_little_endian_signed():
    assert ice.Writer().long(-2).bytes() == b"\xfe" + b"\xff" * 7
    assert ice.Reader(b"\xfe" + b"\xff" * 7).long() == -2


def test_enum_width_follows_largest_enumerator():
    assert ice.Writer().enum(5, 12).bytes() == b"\x05"
    assert ice.Writer().enum(5, 200).bytes() == b"\x05\x00"
    assert ice.Writer().enum(5, 40000).bytes() == b"\x05\x00\x00\x00"


def test_truncated_data_raises():
    with pytest.raises(ice.IceError):
        ice.Reader(b"\x05ab").string()


def test_header_roundtrip():
    h = ice.parse_header(ice.build_header(ice.REQUEST, 42))
    assert (h.protocol, h.encoding, h.message_type, h.compression, h.size) == ((1, 0), (1, 0), ice.REQUEST, 0, 42)
    assert h.type_name == "request"


def test_header_rejects_bad_magic_and_short_input():
    with pytest.raises(ice.IceError):
        ice.parse_header(b"XXXX" + b"\x00" * 10)
    with pytest.raises(ice.IceError):
        ice.parse_header(b"IceP")


def test_request_roundtrip():
    req = ice.Request(7, "mySpinICE", "ConnectedRide", [], "getMySpinICEveh", ice.NORMAL, {"k": "v"}, (1, 1), b"\x01\x02\x03")
    frame = ice.build_request(req)
    assert ice.parse_header(frame).size == len(frame)
    assert ice.parse_request(frame) == req


def test_reply_ok_and_error_payloads():
    ok = ice.build_reply(9, ice.REPLY_OK, b"\xaa")
    assert ice.parse_reply(ok) == (9, ice.REPLY_OK, b"\xaa")
    err = ice.build_reply(9, ice.REPLY_OPERATION_NOT_EXIST, b"opaque")
    assert ice.parse_reply(err) == (9, ice.REPLY_OPERATION_NOT_EXIST, b"opaque")


def test_request_parser_rejects_a_reply():
    with pytest.raises(ice.IceError):
        ice.parse_request(ice.build_reply(1, ice.REPLY_OK))


def test_encapsulation_size_includes_its_own_header():
    enc = ice.encapsulation(b"abc")
    assert enc[:4] == (3 + 6).to_bytes(4, "little") and enc[4:6] == b"\x01\x01" and enc[6:] == b"abc"
