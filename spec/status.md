# Status and open questions

"Confirmed" below means read in shipped software or independently reported. Observations made by the authors on one real 6.5 inch cluster are tagged **bike** and described in [07](07-observed-on-a-cluster.md); they apply to that cluster and firmware only.

## Coverage

| Area | State | Basis |
|---|---|---|
| Ice interfaces, enums, structs, classes, exceptions | Reconstructed (13 interfaces, 49 enums, 70 classes, 13 structs, 15 exceptions) | static analysis of app v5.9 |
| Enumerator wire values | Reconstructed, including non-contiguous ones | static analysis |
| Optional-member tags of classes | Reconstructed; the first eleven `MotorbikeDataRiding` tags agree with open-connected-tft | static analysis; one public cross-check |
| `MySpinICEmsg` layout and the 13 message ids | Confirmed in the app | static analysis |
| Field use of Hello, country code, credentials, state, error and focus messages | Confirmed in the app's code paths | static analysis |
| Ice framing | Follows the public Ice specification; unit-tested; accepted by a real 6.5 inch cluster | specification, bike |
| Ice over RFCOMM channel 5, `ConnectedRide/SessionFactory`, data sessions, the HMI callback, absence of `createMySpinICESession` on one 6.5 inch cluster | Observed | bike |
| Ice transport (IceBT), endpoint format, `ConnectedRide/SessionFactory` identity, SDP UUIDs used to recognise a cluster | Read in the app | static analysis |
| Class of device `0x5a020c`, A2DP/HFP requirement | Reported by third parties | 3p |
| Unresolved optional arguments of four operations | Resolved from the server-side skeletons in the app | static analysis |
| LIN serial link, mount types, baud rates, bike-data schema, handlebar focus | Enumerations and structure read; frame layouts and handshake not decoded | static analysis |
| Cradle BLE | GATT UUID families found; two roles inferred; payload formats unknown | static analysis |
| mySPIN packet vocabulary per generation (1.0 to 2.0), compression bit mask, head-unit types | Read in the app; where the app and pi-carplay-motorrad overlap, the ids agree | static analysis |
| mySPIN 9 byte packet header | Reported by a third party; not corroborated by the app | 3p |
| USB accessory transport | Present in the app; handshake strings unknown | static analysis |

## Open questions

1. **Which clusters implement which interfaces.** One 6.5 inch cluster (`IccB`, software 24.11.30) serves `SessionFactory_Vehicle` and the data service, has no `createMySpinICESession`, and has `createHMISession` but did not create a session for the minimal HMI document tried. Other clusters, other firmware versions and the 10.25 inch cluster are untested here; `NavigationView_Vehicle` has not been reached.
2. **Cluster generations.** `IccB` is a 6.5 inch cluster. The mapping of `IccA`, `IccLow` and `IccNext` to physical clusters is unknown.
3. **The HMI description XML.** Root, namespace and the `menus` / `menu` outline are known; the full schema and the menu id encoding are not. A real cluster rejects a document with one empty menu as invalid (see [07](07-observed-on-a-cluster.md)), so required children or attributes are missing from the outline.
4. **`PhoneMySpinState`, `PhoneType`, `BundleId`** are defined but never sent or handled by app v5.9 (the enum is their only reference). Whether any cluster uses them is unknown.
5. **Which clusters negotiate which mySPIN generation and compression** (in particular whether any uses the 2.0 H264 streaming path), the packet header layout, the payload layouts, and the USB accessory identity strings.
6. **Interaction with the Connected Ride Navigator.** The app contains the navigator's LIN and focus code (`PRIORITY_CRN_*`, serial `/dev/ttyHS2`), so its link to the bike is understood at the enumeration level ([06](06-lin-and-cradle.md)). Whether the navigator itself offers any of the cluster interfaces is not known.
7. **LIN frames.** Frame ids, written fields and scale constants are extracted for all decoders; byte and bit layouts are transcribed for every bike-data frame (0, 1, 5 to 12) and the key and focus frames. Still open: frame 28 (opaque), the handlebar-type variants of the key frame, the enumerator mappings for gear and the status fields, the meaning of the handshake payload bytes, the meaning of the third SDP UUID, the BLE characteristic roles and payload formats.

8. **Observed on the cluster, unexplained.** The 32 byte `vehicleId` of `getProperties`; why the data session proxy advertises `tcp 127.0.0.1:7000` (does that port answer on a Wi-Fi interface if the cluster has one enabled?); the purpose of the two UUIDs this cluster does not advertise; populated `MotorbikeData` masks and the values they return; the callbacks after a successful HMI session.
9. **The Connected Ride Navigator was not probed.** Nothing in [07](07-observed-on-a-cluster.md) applies to it.

## How to help

Captures from your own bike, confirmation on a specific cluster, and the unresolved items above are the most valuable contributions. See [CONTRIBUTING](../CONTRIBUTING.md).
