# Transport: Bluetooth and Ice framing

## Bluetooth

| Item | Value | Evidence |
|---|---|---|
| Link | Bluetooth classic, RFCOMM (serial port profile) | third-party |
| BMW service UUID | `c707050e-efae-1449-3913-c191e5bb32dc` | third-party; **not found as a literal string in the app (v5.9)**, so the app likely builds it differently |
| Class of device presented by a client | `0x5a020c` (phone) | third-party: the cluster only lists devices of this class when pairing |
| Other profiles a client must expose | A2DP and HFP | third-party |
| Pairing | Initiated from the bike's menu: Settings, Connections, Mobile device | third-party |

The Android permissions the app requests for this are `BLUETOOTH_SCAN`, `BLUETOOTH_CONNECT`, `BLUETOOTH_ADVERTISE`, `NEARBY_WIFI_DEVICES`, `ACCESS_FINE_LOCATION` and `CHANGE_WIFI_STATE`, consistent with a Bluetooth bootstrap followed by Wi-Fi.

## Ice framing

The cluster speaks Ice. Third-party work reports **Ice protocol 1.0 with encoding 1.1**.

Every Ice message starts with a 14 byte header:

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | magic `IceP` |
| 4 | 1+1 | protocol major, minor |
| 6 | 1+1 | encoding major, minor |
| 8 | 1 | message type: 0 request, 1 batch request, 2 reply, 3 validate connection, 4 close connection |
| 9 | 1 | compression: 0 not supported, 1 supported but not used, 2 compressed |
| 10 | 4 | total message size including the header, little endian |

A request body then carries: request id (int), object identity (name and category strings), facet (string sequence), operation name, mode byte (0 normal, 1 nonmutating, 2 idempotent), context (string dictionary), and an encapsulation holding the marshalled parameters (int size, encoding major and minor, payload).

[`src/connectedride/ice.py`](../src/connectedride/ice.py) builds and parses these frames and is covered by tests. The framing follows the public Ice specification; it has not been checked against a capture from a cluster.

## Object identities

The identities under which the cluster publishes `SessionFactory_Vehicle`, and under which the phone publishes its `*_App` servants, are **not yet recovered**. They are needed to address the first call. See [status](status.md).
