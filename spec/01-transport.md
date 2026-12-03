# Transport: Bluetooth and Ice framing

## Bluetooth

| Item | Value | Evidence |
|---|---|---|
| Link | Bluetooth classic, RFCOMM (serial port profile) | third-party |
| BMW service UUID (Ice endpoint) | `c707050e-efae-1449-3913-c191e5bb32dc` | app, third-party |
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

[`src/connectedride/ice.py`](../src/connectedride/ice.py) builds and parses these frames and is covered by tests. The framing follows the public Ice specification and was accepted by a real cluster (see [07](07-observed-on-a-cluster.md)).

## How the app finds and addresses the cluster **[app]**

**Recognising a cluster.** The app inspects the phone's bonded devices. The candidate devices are the bonded ones whose name **starts with** `ICC` or `BMW Motorrad`; a device is recognised as an ICC when its SDP service-UUID list contains any of the three UUIDs below. The app's log message for an accepted device says "Navigator ICC", and nothing at that point distinguishes a navigator from a cluster:

| UUID | Note |
|---|---|
| `c707050e-efae-1449-3913-c191e5bb32dc` | the Ice service UUID |
| `dc32bbe5-91c1-1339-4914-aeef0e0507c7` | the same UUID with its bytes in reverse order |
| `a96f9e76-ab2e-869c-40e3-1da0c086a07a` | a third identifier; purpose not established |

**Ice transport.** Ice runs over ZeroC's **IceBT** plugin (`Ice.Plugin.IceBT=IceBT.PluginFactory`), so a standard Ice client with the Bluetooth plugin can connect. The app builds the endpoint as `bt -u c707050e-efae-1449-3913-c191e5bb32dc -a "<bluetooth address>"`. It also knows `tcp -h <host> -p <port>` and a compressed `tcp -z -h ...` form, used when the cluster is reached over Wi-Fi.

**Object identity.** The cluster's session factory is addressed as the stringified proxy

```text
ConnectedRide/SessionFactory:bt -u c707050e-efae-1449-3913-c191e5bb32dc -a "<address>"
```

that is, **category `ConnectedRide`, name `SessionFactory`**. The phone creates an object adapter named `ConnectedRide` (properties `ConnectedRide.Endpoints` and `ConnectedRide.PublishedEndpoints`). Its servants use generated identities and are handed to the cluster as proxies in the `create...Session` calls, so no other fixed identity is needed. `createHMISession` is the exception: it takes the phone's HMI `Ice::Identity` explicitly.

**Communicator settings** the app applies: `Ice.ACM.Close=4`, `Ice.ACM.Heartbeat=0`, `Ice.ACM.Timeout=15`, a server thread pool of size 1, and `Ice.Default.InvocationTimeout=5000` (milliseconds).
