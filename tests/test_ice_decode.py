"""Decoder tests. Vectors marked "captured" come from replies of a real 6.5 inch cluster; identifiers that tie a
reply to one vehicle were replaced with synthetic values, the layout is unchanged."""
import pytest

from connectedride import ice
from connectedride.ice_decode import (
    Model,
    decode_object_not_exist,
    decode_user_exception,
    decode_value,
    read_proxy,
)

MODEL = Model.load()


def vsize(tag: int, payload: bytes) -> bytes:
    return bytes([(tag << 3) | 5]) + ice.Writer().size(len(payload)).bytes() + payload


def string_tlv(tag: int, text: str) -> bytes:
    # a string is self-delimiting: tag/format byte, then the string's own size and bytes
    return bytes([(tag << 3) | 5]) + ice.Writer().string(text).bytes()


def logistic(version_swp=(1, 2, 3), vin="WB1AAAAAAAAAAAAAA") -> bytes:
    body = (
        b"\x01\x25" + ice.Writer().string("::ConnectedRide::LogisticBikeData").bytes()
        + vsize(1, bytes(version_swp)) + vsize(2, bytes((4, 5, 6)))
        + string_tlv(3, "0K00") + string_tlv(4, "0N00") + string_tlv(5, "0123")
        + string_tlv(6, "AB12CD34") + string_tlv(7, vin)
        + bytes([(8 << 3) | 4, 1])  # Cluster = IccB, format Size
        + b"\xff"
    )
    return body


def test_logistic_bike_data_with_optional_members():
    v = decode_value("LogisticBikeData", logistic(), MODEL)
    assert v["__type__"] == "::ConnectedRide::LogisticBikeData"
    assert v["IccVersionSwp"] == {"MajorVersion": 1, "MinorVersion": 2, "PatchVersion": 3}
    assert v["IccVersionIce"] == {"MajorVersion": 4, "MinorVersion": 5, "PatchVersion": 6}
    assert (v["TypeKey"], v["ColorCode"], v["TimeCriteria"], v["SACodes"]) == ("0K00", "0N00", "0123", "AB12CD34")
    assert v["VIN17"] == "WB1AAAAAAAAAAAAAA"
    assert v["Cluster"] == "IccB"


def test_session_factory_properties_is_a_vehicle_identity():
    # captured layout: enum (one byte) then a 32 byte sequence
    payload = b"\x00" + b"\x20" + bytes(range(32))
    v = decode_value("SessionFactoryProperties", payload, MODEL)
    assert v["vehicleIdentity"]["vehicleType"] == "VehicleType_Unknown"
    assert v["vehicleIdentity"]["vehicleId"] == bytes(range(32))


def test_empty_motorbike_data_object_captured():
    payload = bytes.fromhex("01211e3a3a436f6e6e6563746564526964653a3a4d6f746f7262696b6544617461")
    assert decode_value("MotorbikeData", payload, MODEL) == {"__type__": "::ConnectedRide::MotorbikeData"}


def test_nested_class_with_inheritance_chain():
    # MotorbikeData{riding{vehicleSpeed=Kmh(value=12.5)}} written in compact format, three slices for Kmh
    def slice_(flags: int, type_id: str, body: bytes = b"") -> bytes:
        return bytes([flags]) + ice.Writer().string(type_id).bytes() + body

    import struct
    kmh = (b"\x01" + slice_(0x01, "::ConnectedRide::Kmh")
           + slice_(0x05, "::ConnectedRide::MutableFloat", bytes([(1 << 3) | 2]) + struct.pack("<f", 12.5) + b"\xff")
           + slice_(0x21, "::ConnectedRide::Mutable"))
    riding = b"\x01" + slice_(0x25, "::ConnectedRide::MotorbikeDataRiding", bytes([(1 << 3) | 7]) + kmh + b"\xff")
    root = b"\x01" + slice_(0x25, "::ConnectedRide::MotorbikeData", bytes([(3 << 3) | 7]) + riding + b"\xff")
    v = decode_value("MotorbikeData", root, MODEL)
    assert v["riding"]["vehicleSpeed"]["value"] == 12.5


def test_user_exception_captured():
    payload = bytes.fromhex(
        "002e3a3a436f6e6e6563746564526964653a3a41757468656e7469636174696f6e4661696c6564457863657074696f6e"
        "201e3a3a436f6e6e6563746564526964653a3a457863657074696f6e426173651e484d49204465736372697074696f6e"
        "20584d4c20697320696e76616c6964"
    )
    exc = decode_user_exception(payload, MODEL)
    assert exc.type_id == "::ConnectedRide::AuthenticationFailedException"
    assert [s.type_id for s in exc.slices][1] == "::ConnectedRide::ExceptionBase"
    assert exc.reason == "HMI Description XML is invalid"


def test_proxy_with_tcp_endpoint_captured():
    payload = bytes.fromhex(
        "2438323238324337442d344136432d343534312d394131372d3732444233323932303138460000000001000101"
        "010100190000000101093132372e302e302e31581b000060ea000000"
    )
    r = ice.Reader(payload)
    proxy = read_proxy(r)
    assert r.remaining() == 0
    assert proxy.name == "82282C7D-4A6C-4541-9A17-72DB3292018F" and proxy.category == ""
    assert proxy.protocol == (1, 0) and proxy.encoding == (1, 1)
    assert proxy.endpoints[0].tcp == ("127.0.0.1", 7000, 60000, False)


def test_null_proxy():
    assert read_proxy(ice.Reader(b"\x00\x00")) is None


def test_unknown_slice_with_size_is_skipped():
    inner = ice.Writer().int_(4 + 3).bytes()  # slice size includes its own four bytes
    unknown = b"\x01" + b"\x11" + ice.Writer().string("::Other::Thing").bytes() + inner + b"abc"
    last = bytes([0x21]) + ice.Writer().string("::ConnectedRide::Mutable").bytes()
    # first slice is not last; second is the (known) base slice
    value = decode_value("Object", unknown + last, MODEL)
    assert value["__type__"] == "::Other::Thing"


def test_unknown_slice_without_size_cannot_be_skipped():
    payload = b"\x01\x21" + ice.Writer().string("::Other::Thing").bytes()
    with pytest.raises(ice.IceError):
        decode_value("Object", payload, MODEL)


def test_object_not_exist_payload_captured():
    payload = bytes.fromhex("094d795370696e4943450d436f6e6e65637465645269646500086963655f70696e67")
    assert decode_object_not_exist(payload) == {
        "name": "MySpinICE", "category": "ConnectedRide", "facet": [], "operation": "ice_ping"}


def test_ice_ids_reply_captured():
    payload = bytes.fromhex(
        "031f3a3a436f6e6e6563746564526964653a3a53657373696f6e466163746f7279273a3a436f6e6e6563746564526964"
        "653a3a53657373696f6e466163746f72795f56656869636c650d3a3a4963653a3a4f626a656374")
    r = ice.Reader(payload)
    assert [r.string() for _ in range(r.size())] == [
        "::ConnectedRide::SessionFactory", "::ConnectedRide::SessionFactory_Vehicle", "::Ice::Object"]


def test_truncated_input_raises():
    with pytest.raises(ice.IceError):
        decode_value("LogisticBikeData", logistic()[:-6], MODEL)
