# Observed on a 6.5 inch cluster

Evidence tag **[bike]**: observed by the authors over Bluetooth on one real cluster, December 2026. Everything on this page describes **one cluster and one firmware**; other clusters and versions may differ. Identifiers that tie a capture to a vehicle (Bluetooth address, VIN, SA codes, the vehicle id) are deliberately left out.

| Item | Observed |
|---|---|
| Advertised name | `ICC6.5in` |
| Class of device (as the host reads it after pairing) | `0x340408` |
| `LogisticBikeData.Cluster` | `IccB` |
| `IccVersionSwp` | 24.11.30 |
| `IccVersionIce` | 3.6.3 |
| Bluetooth chip (PnP record) | USB vendor id `0x108C` (Bosch), product `0x3030`, A2DP/HFP/AVRCP records from ALPS |

## Bluetooth

**Pairing.** The cluster accepts pairing only for a host whose class of device is a phone. A host presenting `0x6c010c` (laptop) got as far as the passkey prompt and was then disconnected by the cluster, three times in a row. The same host with class `0x5a020c` paired on the first attempt. This corroborates the third-party report in [01](01-transport.md).

| Step | Observation |
|---|---|
| Discoverable | While the bike's menu is in pairing mode (Settings, Connections, Mobile device), for a short window only. Attempts after the window lapsed failed with `ConnectionAttemptFailed` and the device vanished from the host's cache. |
| Pairing method | Secure Simple Pairing, numeric comparison; the passkey must be confirmed on both sides. |
| After bonding | The bike kept showing "waiting for confirmation on smartphone". RFCOMM connects were **refused** until the cluster itself opened the link ("started connection attempt to this device"). From then on the host could connect. |

**SDP.** One serial-port record carries the BMW service UUID on **RFCOMM channel 5**:

```text
Service Name: SPP Server 0    UUID: c707050e-efae-1449-3913-c191e5bb32dc    RFCOMM channel 5
```

Besides it: PnP information, Handsfree (RFCOMM channel 3), A2DP sink, AVRCP controller and two PBAP client records. The other two UUIDs the app accepts ([01](01-transport.md)) were **not** advertised by this cluster; the one above is sufficient.

## Ice on RFCOMM channel 5

The cluster sends an Ice `ValidateConnection` frame (protocol 1.0, encoding 1.0) when the channel opens. Requests with encoding-1.1 encapsulations are accepted. The connection is bidirectional: the cluster later sends **requests** to the phone's identities on the same channel.

`ConnectedRide/SessionFactory` exists. Ice's own `ice_ids` lists exactly `::ConnectedRide::SessionFactory`, `::ConnectedRide::SessionFactory_Vehicle` and `::Ice::Object`. `ice_ping` on guessed identities (`MySpinICE`, `RemoteHMI`, `NavigationView`, `MotorbikeDataService`, `Debug`, `Diagnostics`, an empty name and `Admin`) all returned `ObjectNotExistException`: nothing else is reachable at a fixed identity; everything goes through the factory.

| Call | Result |
|---|---|
| `getProperties()` | OK. Decodes as `SessionFactoryProperties{ VehicleIdentity{ vehicleType = VehicleType_Unknown, vehicleId = 32 bytes } }`. The id looks like a digest or random token; its meaning is unknown. |
| `getLogisticBikeData()` | OK. A class instance with every optional member present: software and ICE versions (3 byte structs), type key, colour code, time criteria, SA codes (a long string), the 17 character VIN and `Cluster`. |
| `createDataSession(app, policy)` | OK, see below. |
| `createMySpinICESession(app, p1)` | **`OperationNotExistException`**. This firmware has no mySPIN bootstrap, so there is no Wi-Fi credential hand-off over Ice. |
| `createHMISession(identity, string, ByteSeq, out Locale)` | The operation exists, see below. |

**Data session.** `createDataSession` returns a proxy with a generated identity (36 character upper-case GUID, empty category) whose endpoint is `tcp 127.0.0.1:7000`, timeout 60000 ms, no compression. The loopback address is unusable from the phone; calls on the identity work over the existing Bluetooth connection. `getSubscriptionStatus`, `get`, `subscribe`, `unsubscribe` and `destroyDataSession` were all accepted. With a mask that names no fields the cluster answers with an empty `MotorbikeData` and, naturally, pushed no `notify`. Reading real values needs a populated mask (nested classes with optional tags, see [05](05-vehicle-data.md)); that has not been tried yet.

**HMI session.** `createHMISession` makes the cluster call back **before it replies**: `getHMIDescription()` (no arguments) on the identity passed as the first parameter, on the same channel, with an empty category. Its return type is `ByteSeq`, confirmed because the cluster accepted a byte sequence.

| Phone answers `getHMIDescription` with | Reply to `createHMISession` |
|---|---|
| `ObjectNotExist` | `AuthenticationFailedException`, reason `HMI Description XML could not be fetched` |
| a minimal `RHMIApp` document (the outline in [04](04-navigation-and-hmi.md), one empty menu) | `AuthenticationFailedException`, reason `HMI Description XML is invalid` |

So the cluster validates the document against a schema before it creates the session. A valid document was not found; the callbacks that would follow (`getMenuItems`, `findMenuItem`, `setLocale`) were therefore never observed.

**Exceptions** use the compact slice format: per slice a flags byte (`0x00`, then `0x20` for the last), the type id as a string, no slice sizes; `ExceptionBase` contributes the `reason` string. A malformed `createHMISession` request (an identity followed by bytes that do not fit the signature) produced an `UnknownLocalException` whose text was verbose, about 13 KB, and contained source paths of the firmware's build host; the full text was not captured.

## What this settles

| Question from [status](status.md) | Answer for this cluster |
|---|---|
| Does a 6.5 inch cluster serve `SessionFactory_Vehicle` over Bluetooth? | Yes |
| ... the data service? | Yes: sessions open, close, subscribe and unsubscribe cleanly |
| ... `RemoteHMI_Vehicle`? | Reachable; no session created yet because the HMI document did not validate |
| ... `MySpinICE_Vehicle`? | No (`OperationNotExist`) |
| Which physical cluster is `IccB`? | A 6.5 inch cluster advertising as `ICC6.5in` |

[`tests/test_ice_decode.py`](../tests/test_ice_decode.py) holds the decoder tests; the vectors marked "captured" there are real replies with vehicle identifiers replaced.
