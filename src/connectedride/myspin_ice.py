"""The MySpinICE control messages of the ConnectedRide Bluetooth channel.

`MySpinICEmsg` is the single envelope used by both operations of `MySpinICE_Vehicle` and
`MySpinICE_App`. Every function (hello, Wi-Fi credentials, country code, focus, state reports) is a
`MessageID` in that envelope. See spec/02-session-and-wifi.md for the evidence behind each builder.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from .ice import Reader, Writer


class MessageID(IntEnum):
    Hello = 0
    HelloAck = 1
    CountryCode = 2
    WlanCredentialsAP = 3
    WlanCredentialsP2P = 4
    ClusterWlanState = 5
    PhoneWlanState = 6
    ClusterWlanError = 7
    PhoneWlanError = 8
    PhoneMySpinState = 9
    PhoneType = 10
    MmcFocus = 11
    BundleId = 12


class CltWlanState(IntEnum):
    """Cluster (TFT) Wi-Fi state, carried in `val0` of ClusterWlanState."""
    Base = 0
    BTDisconnected = 1
    BTConnected = 2
    BTConnected_WlanDisabled = 3
    BTConnected_WlanDisabed_ConfigureWlan = 4  # spelling as shipped
    BTConnected_WlanEnabled = 5
    BTConnected_WlanEnabled_Connected = 6
    BTConnected_WlanEnabled_WrongWlan = 7
    BTConnected_WlanEnabled_Unauthorised = 8
    BTConnected_WlanEnabled_NotPaired = 9


class PhWlanState(IntEnum):
    """Phone Wi-Fi state, carried in `val0` of PhoneWlanState."""
    Disabled = 0
    Disabled_NoPermissions = 1
    Enabled = 2
    Enabled_NoPermissions = 3
    Connected = 4
    Connected_Unknown = 5


class WlanError(IntEnum):
    """Used for both cltWlanError (cluster) and phWlanError (phone); the names differ only by prefix."""
    None_ = 0
    WrongWlan = 1
    NotPaired = 2
    Unauthorised = 3
    NotConnected = 4


class MmcFocusRequest(IntEnum):
    ClusterHasFocus = 0
    AppHasFocus = 1


class PhMySpinState(IntEnum):
    PhoneUnlocked = 0
    PhoneLocked = 1
    ConnectionOK = 2
    ConnectionNotOK = 3


MAX_MESSAGE_ID = max(MessageID)  # drives the Ice enum width (one byte while below 127)


@dataclass
class MySpinICEmsg:
    """Wire order: msgId, sessionId, val0..val4 (long), str0..str4 (string)."""

    msgId: MessageID = MessageID.Hello
    sessionId: str = ""
    val: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)
    str_: tuple[str, str, str, str, str] = ("", "", "", "", "")

    # convenience accessors matching the field names in the app
    @property
    def val0(self) -> int:
        return self.val[0]

    @property
    def str0(self) -> str:
        return self.str_[0]

    @property
    def str4(self) -> str:
        return self.str_[4]

    def encode(self) -> bytes:
        w = Writer()
        w.enum(int(self.msgId), int(MAX_MESSAGE_ID))
        w.string(self.sessionId)
        for v in self.val:
            w.long(v)
        for s in self.str_:
            w.string(s)
        return w.bytes()

    @classmethod
    def decode(cls, data: bytes) -> MySpinICEmsg:
        r = Reader(data)
        msg_id = MessageID(r.enum(int(MAX_MESSAGE_ID)))
        session = r.string()
        vals = tuple(r.long() for _ in range(5))
        strs = tuple(r.string() for _ in range(5))
        if r.remaining():
            raise ValueError(f"{r.remaining()} trailing bytes after MySpinICEmsg")
        return cls(msg_id, session, vals, strs)  # type: ignore[arg-type]


# ---- builders: the same messages the Android app composes (see spec/02-session-and-wifi.md) ----

def hello_reply(session_id: str, phone_type: str = "Android") -> MySpinICEmsg:
    """Phone's answer to the cluster's Hello: session id in str0, phone type in str1."""
    return MySpinICEmsg(MessageID.Hello, "", (0,) * 5, (session_id, phone_type, "", "", ""))


def request_wlan_credentials_ap(session_id: str) -> MySpinICEmsg:
    """Reply carries str0 = SSID and str4 = passphrase."""
    return MySpinICEmsg(MessageID.WlanCredentialsAP, session_id)


def request_wlan_credentials_p2p(session_id: str) -> MySpinICEmsg:
    """Reply carries str0 = Wi-Fi Direct device name and str4 = WPS PIN."""
    return MySpinICEmsg(MessageID.WlanCredentialsP2P, session_id)


def country_code(session_id: str, code: str) -> MySpinICEmsg:
    return MySpinICEmsg(MessageID.CountryCode, session_id, (0,) * 5, (code, "", "", "", ""))


def mmc_focus(session_id: str, request: MmcFocusRequest) -> MySpinICEmsg:
    return MySpinICEmsg(MessageID.MmcFocus, session_id, (int(request), 0, 0, 0, 0))


def phone_wlan_state(session_id: str, state: PhWlanState) -> MySpinICEmsg:
    return MySpinICEmsg(MessageID.PhoneWlanState, session_id, (int(state), 0, 0, 0, 0))


def phone_wlan_error(session_id: str, error: WlanError) -> MySpinICEmsg:
    return MySpinICEmsg(MessageID.PhoneWlanError, session_id, (int(error), 0, 0, 0, 0))
