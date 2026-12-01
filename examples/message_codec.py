"""Encode and decode ConnectedRide control messages offline.

Run from the repository root:  python examples/message_codec.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from connectedride import ice  # noqa: E402
from connectedride import myspin_ice as m

# 1. Ask the cluster for its Wi-Fi Direct credentials.
request = m.request_wlan_credentials_p2p("session-1")
print("MySpinICEmsg bytes:", request.encode().hex())

# 2. Wrap it as the parameter encapsulation of an Ice request frame.
#    The object identity is a placeholder: the real identities are an open question (spec/status.md).
frame = ice.build_request(ice.Request(1, "PLACEHOLDER", "", [], "getMySpinICEveh", ice.NORMAL, {}, (1, 1), request.encode()))
print("Ice frame:", frame.hex())

# 3. Parse it back.
parsed = ice.parse_request(frame)
print(parsed.operation, m.MySpinICEmsg.decode(parsed.params))
