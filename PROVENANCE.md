# Provenance

How the contents of this repository were obtained, so that others can check, reproduce or challenge them.

## Source material

| Item | Detail |
|---|---|
| Application | BMW Motorrad Connected, Android package `com.bmw.ConnectedRide`, version 5.9 (code 50900089), installed from Google Play on the author's own phone |
| Base APK SHA-256 | `c1acc94968183966291fd9050431a3148af7310f69c31ef542a6aaea6c5b8a6d` |
| What was read | Declarations (class, field and method signatures), enumerator constants, the manifest and resource names, strings, and the bodies of the control-channel code paths listed in the specification |
| What was not read | App data, credentials, tokens, server traffic, firmware of any device |
| Execution | The app was not run for analysis. No device was probed. Nothing was sent to a motorcycle |

The APK, its decoded form and any decompiled sources are **not** part of this repository and must not be added.

## Tools

| Step | Tool |
|---|---|
| Resource and smali decoding | apktool |
| Class and method inspection, decompilation of selected methods | JADX (through a headless bridge) |
| Cross-checks | `strings` over the DEX and native libraries |
| Reconstruction | [`tools/extract_slice.py`](tools/extract_slice.py), original code |

## What the extractor reads

Ice's Java mapping generates regular code. For every type the extractor reads only declarations:

- **Enumerations**: the constant names and their wire values from the static initializer. The wire value (not the ordinal) is what Ice encodes.
- **Structs, classes, exceptions**: member names and types from the field list; wire order from the write routine; optional tags from the optional-presence guards in that routine.
- **Interfaces**: operations from the proxy helper's public methods, parameter and return types from their descriptors, thrown exceptions from `Throws` annotations, idempotency from the operation mode used when the call is made, base interfaces from the type-id list.
- **Obfuscated names**: some proxy interfaces and optional wrappers are renamed by the app's shrinker (for example `v2`, `J0`). They are resolved through the proxy helpers that implement them.

## Skeleton-assisted resolution

The proxy classes show only opaque wrapper types for out parameters and optional arguments. For four operations the generated **server-side skeleton** in the same app (`_<Interface>Disp._iceD_<operation>`), which unmarshals the request and marshals the reply, was read instead:

| Operation | What the skeleton does |
|---|---|
| `SessionFactory_Vehicle.createHMISession` | reads an identity, a string and a byte sequence; returns a proxy and writes a `Locale` back (out parameter) |
| `RemoteHMI_App.findMenuItem` | returns an optional int, tag 1 |
| `RemoteHMI_App.activateMenuItem` | returns an optional class instance (tag 1) and an optional dictionary from int to class instance (tag 2) |
| `Debug_App.simulatePosition` | reads two floats and an optional `GpsPosition`, tag 1 |

These are encoded as an explicit table in [`tools/extract_slice.py`](tools/extract_slice.py) (`SKELETON_RESOLVED`) rather than inferred by the parser. The dictionary typedef `IntObjectDict` is named by this repository; the app's own name for it is obfuscated.

## LIN and cradle data

[`tools/extract_lin.py`](tools/extract_lin.py) reads the Kotlin enumerations, the UUID constants and the `kotlinx.serialization` descriptor of the bike-data class from the `com.bmw.connride.lin`, cradle and Bluetooth discovery packages into [`data/lin.json`](data/lin.json). Frame layouts, the serial handshake and BLE payloads were not decoded.

## mySPIN vocabulary

[`tools/extract_myspin.py`](tools/extract_myspin.py) reads the packet-type-to-label helper of each protocol generation (`PacketUtilV10x` to `V20x`), the head-unit type enumeration, the compression bit-mask names and two connector constants into [`data/myspin.json`](data/myspin.json). Packet payload layouts and the packet header were not decoded.

## Known limits

- Parameter names do not survive compilation; they appear as `p0`, `p1`, ...
- The class of the instances returned by `activateMenuItem` is declared as `Object`; the skeleton does not name it.
- No Slice compiler was available while generating the file. [`tests/test_data_consistency.py`](tests/test_data_consistency.py) checks that every type is declared before it is used and that braces balance; it does not replace compiling the file with `slice2*`.
- Operations that Ice's Java mapping prefixes with an underscore because they clash with `java.lang.Object` (for example `notify`) are emitted with their Slice name.
- Static analysis shows what the app can do, not what a given cluster accepts.

## Cross-checks performed

- The service UUID `c707050e-efae-1449-3913-c191e5bb32dc` found in the app matches the one reported by third-party projects.
- The first eleven optional tags of `MotorbikeDataRiding` were compared with the open-connected-tft definition and agree.
- The Wi-Fi Direct credential flow (device name and PIN returned by `getMySpinICEveh(WlanCredentialsP2P)`) agrees with the description in pi-carplay-motorrad.
- The unit tests round-trip every message id and check enumerations in the code against the extracted model.

## Third-party information

Items tagged **3p** in the specification (Bluetooth service UUID and class of device, the mySPIN packet table, the Wi-Fi announcement port) come from the public projects listed in the README and were not independently re-derived here.
