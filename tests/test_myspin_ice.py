import pytest

from connectedride import myspin_ice as m


def test_empty_hello_has_known_wire_length_and_bytes():
    # msgId(1) + sessionId empty(1) + 5 longs(40) + 5 empty strings(5)
    data = m.MySpinICEmsg().encode()
    assert len(data) == 47
    assert data == b"\x00" + b"\x00" + b"\x00" * 40 + b"\x00" * 5


def test_hand_built_vector_decodes():
    # msgId=WlanCredentialsP2P(4), sessionId="abc", val0=1, str0="Pi", rest empty
    raw = bytes([4, 3]) + b"abc" + (1).to_bytes(8, "little") + b"\x00" * 32 + bytes([2]) + b"Pi" + b"\x00" * 4
    msg = m.MySpinICEmsg.decode(raw)
    assert msg.msgId is m.MessageID.WlanCredentialsP2P
    assert (msg.sessionId, msg.val0, msg.str0) == ("abc", 1, "Pi")
    assert msg.encode() == raw


def test_roundtrip_all_message_ids():
    for mid in m.MessageID:
        msg = m.MySpinICEmsg(mid, "s-" + mid.name, (1, -2, 3, -4, 5), ("a", "b", "c", "d", "e"))
        assert m.MySpinICEmsg.decode(msg.encode()) == msg


def test_trailing_bytes_rejected():
    with pytest.raises(ValueError):
        m.MySpinICEmsg.decode(m.MySpinICEmsg().encode() + b"\x00")


def test_unknown_message_id_rejected():
    with pytest.raises(ValueError):
        m.MySpinICEmsg.decode(bytes([99]) + b"\x00" * 46)


def test_builders_match_the_app_field_usage():
    h = m.hello_reply("S1")
    assert (h.msgId, h.str0, h.str_[1]) == (m.MessageID.Hello, "S1", "Android")
    assert m.request_wlan_credentials_p2p("S1").msgId is m.MessageID.WlanCredentialsP2P
    assert m.request_wlan_credentials_ap("S1").msgId is m.MessageID.WlanCredentialsAP
    assert m.country_code("S1", "DE").str0 == "DE"
    assert m.mmc_focus("S1", m.MmcFocusRequest.AppHasFocus).val0 == 1
    assert m.phone_wlan_state("S1", m.PhWlanState.Connected).val0 == 4
    assert m.phone_wlan_error("S1", m.WlanError.WrongWlan).val0 == 1
