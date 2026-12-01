# Status and open questions

Nothing in this repository has been verified against a cluster by its authors. "Confirmed" below means read in shipped software or independently reported, not exercised on a bike.

## Coverage

| Area | State | Basis |
|---|---|---|
| Ice interfaces, enums, structs, classes, exceptions | Reconstructed (13 interfaces, 49 enums, 70 classes, 13 structs, 15 exceptions) | static analysis of app v5.9 |
| Enumerator wire values | Reconstructed, including non-contiguous ones | static analysis |
| Optional-member tags of classes | Reconstructed; the first eleven `MotorbikeDataRiding` tags agree with open-connected-tft | static analysis; one public cross-check |
| `MySpinICEmsg` layout and the 13 message ids | Confirmed in the app | static analysis |
| Field use of Hello, country code, credentials, state, error and focus messages | Confirmed in the app's code paths | static analysis |
| Ice framing | Follows the public Ice specification; unit-tested | specification |
| Ice transport (IceBT), endpoint format, `ConnectedRide/SessionFactory` identity, SDP UUIDs used to recognise a cluster | Read in the app | static analysis |
| Class of device `0x5a020c`, A2DP/HFP requirement | Reported by third parties | 3p |
| Unresolved optional arguments of four operations | Resolved from the server-side skeletons in the app | static analysis |
| LIN serial link, mount types, baud rates, bike-data schema, handlebar focus | Enumerations and structure read; frame layouts and handshake not decoded | static analysis |
| Cradle BLE | GATT UUID families found; two roles inferred; payload formats unknown | static analysis |
| mySPIN packet vocabulary per generation (1.0 to 2.0), compression bit mask, head-unit types | Read in the app; where the app and pi-carplay-motorrad overlap, the ids agree | static analysis |
| mySPIN 9 byte packet header | Reported by a third party; not corroborated by the app | 3p |
| USB accessory transport | Present in the app; handshake strings unknown | static analysis |

## Open questions

1. ~~Object identities~~ Resolved: `ConnectedRide/SessionFactory`; the phone's servants use generated identities (see [01](01-transport.md)). Still unconfirmed against a cluster.
2. **Which clusters implement which interfaces.** The app contains all of them. Whether a 6.5 inch cluster serves `MySpinICE_Vehicle`, `RemoteHMI_Vehicle` or `NavigationView_Vehicle` is untested; only the data service has been shown on a 6.5 inch cluster (by third parties).
3. **Cluster generations.** Mapping of `ClusterType` (`IccA`, `IccB`, `IccLow`, `IccNext`) to physical clusters.
4. ~~Unresolved optional tags~~ Resolved from the skeletons (see [PROVENANCE](../PROVENANCE.md)). The concrete class returned by `activateMenuItem` is still declared as `Object`.
5. **The HMI description XML.** Root, namespace and the `menus` / `menu` outline are known; the full schema and the menu id encoding are not.
6. **`PhoneMySpinState`, `PhoneType`, `BundleId`** are defined but never sent or handled by app v5.9 (the enum is their only reference). Whether any cluster uses them is unknown.
7. **Which clusters negotiate which mySPIN generation and compression** (in particular whether any uses the 2.0 H264 streaming path), the packet header layout, the payload layouts, and the USB accessory identity strings.
8. **Interaction with the Connected Ride Navigator.** The app contains the navigator's LIN and focus code (`PRIORITY_CRN_*`, serial `/dev/ttyHS2`), so its link to the bike is understood at the enumeration level ([06](06-lin-and-cradle.md)). Whether the navigator itself offers any of the cluster interfaces is not known.
9. **LIN frames.** Frame ids, written fields and scale constants are extracted for all decoders; byte and bit layouts are transcribed for every bike-data frame (0, 1, 5 to 12) and the key and focus frames. Still open: frame 28 (opaque), the handlebar-type variants of the key frame, the enumerator mappings for gear and the status fields, the meaning of the handshake payload bytes, the meaning of the third SDP UUID, the BLE characteristic roles and payload formats.

## How to help

Captures from your own bike, confirmation on a specific cluster, and the unresolved items above are the most valuable contributions. See [CONTRIBUTING](../CONTRIBUTING.md).
