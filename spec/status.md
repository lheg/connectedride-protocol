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
| Bluetooth service UUID, class of device | Reported by third parties; UUID not found as literal in the app | 3p |
| mySPIN packet table | Reported by a third party; not compared with the app | 3p |
| USB accessory transport | Present in the app; handshake strings unknown | static analysis |

## Open questions

1. **Object identities.** Under what Ice identity does the cluster publish `SessionFactory_Vehicle`, and what identity must the phone's servants use?
2. **Which clusters implement which interfaces.** The app contains all of them. Whether a 6.5 inch cluster serves `MySpinICE_Vehicle`, `RemoteHMI_Vehicle` or `NavigationView_Vehicle` is untested; only the data service has been shown on a 6.5 inch cluster (by third parties).
3. **Cluster generations.** Mapping of `ClusterType` (`IccA`, `IccB`, `IccLow`, `IccNext`) to physical clusters.
4. **Unresolved optional tags** in four operations: `RemoteHMI_App.activateMenuItem`, `RemoteHMI_App.findMenuItem`, `SessionFactory_Vehicle.createHMISession` (the optional locale), and `Debug_App.simulatePosition`. They appear as `UNRESOLVED` comments in the Slice file.
5. **The `getHMIDescription` blob** and the menu protocol details.
6. **Senders of `PhoneMySpinState`, `PhoneType`, `BundleId`.** Defined but not located in the app's call paths.
7. **mySPIN frame compression modes** and the USB accessory identity strings.
8. **Interaction with the Connected Ride Navigator.** The navigator is a separate device with its own Wi-Fi, Bluetooth and SIM; how (or whether) it speaks this protocol is not known.

## How to help

Captures from your own bike, confirmation on a specific cluster, and the unresolved items above are the most valuable contributions. See [CONTRIBUTING](../CONTRIBUTING.md).
