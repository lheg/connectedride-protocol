# LIN, the cradle and the handlebar controller

The ConnectedRide stack has a second, lower layer that is independent of the cluster protocol in the other documents: reading the bike's **LIN bus** through the phone or navigator **cradle**. This is how the Connected Ride Navigator and the cradle-mounted phone receive bike data and handlebar (multi-controller) input. Everything here is **[app]** (static analysis of v5.9) unless marked otherwise.

## Architecture

```mermaid
flowchart LR
    Bike[Bike LIN bus] --- Mount[Cradle / navigation preparation]
    Mount -- UART --> Serial[LinSerialConnection<br/>/dev/ttyHS2]
    Mount -- LIN-to-BLE bridge --> BLE[Cradle BLE manager]
    Serial --> Svc[ILinService]
    BLE --> Svc
    Svc -->|BikeData JSON| Apps[Navigation, hub, UI]
    Svc -->|KeyEvent| Apps
    Svc -->|MmcFocus| Apps
```

The app defines an Android service interface `ILinService` with four callbacks: bike data, connection status, key events and multi-controller focus. Two sources feed it (`LinSource`): **SERIAL** and **BLE**.

| Source | Meaning |
|---|---|
| Serial | A UART on the device itself, `/dev/ttyHS2` (the Qualcomm high-speed UART naming). This is the path used on the Navigator, whose cradle contacts connect straight to the SoC. The service looks for the path, opens it, performs a handshake, and runs a watchdog; if closing the port takes more than 10 seconds it deliberately kills itself to release the resource |
| BLE | A LIN-to-BLE bridge in the phone cradle (settings screens are named "LinToBle"). See [the BLE section](#cradle-ble) |

The service starts its serial connection when the device is charging or plugged in and stops it again after the bike is gone.

## Connection state

`LinConnectionStatus`: `CONNECTING` 0, `CONNECTED_TO_MOUNT` 1, `CONNECTED_TO_BIKE` 2, `DISCONNECTED` 3. When the status becomes `CONNECTED_TO_BIKE` the service broadcasts `com.bmw.connride.lin.service.LinService.ACTION_CONNECTED_TO_BIKE` to the navigation and hub modules.

## Mount types and serial speed

| `MountType` | Value | | `BaudRate` | Value | Baud |
|---|---|---|---|---|---|
| NotAvailable | 0 | | ExtremeLowSpeed | 1 | 2400 |
| Mount | 1 | | LowestSpeed | 2 | 9600 |
| MountWithLin | 2 | | LowSpeed | 3 | 19200 |
| MountWithKeys | 3 | | MediumSpeed | 4 | 57600 |
| AutoMount | 4 | | HighSpeed | 5 | 115200 |
| MotoDevelopment | 5 | | HighestSpeed | 6 | 230400 |
| AvtnAutoXm | 6 | | ExtremeHighSpeed | 7 | 460800 |
| AvtnClaAudio | 7 | | MaxSpeed | 8 | 921600 |
| AvtnBareWire | 8 | | | | |
| MotoXm | 9 | | | | |
| Invalid | 10 | | | | |

`MountWithKeys` and `MountWithLin` suggest cradle variants with and without handlebar-key and LIN support. The serial stream is read by a `LinFrameReader` (about 18 frame types, most with obfuscated names). Three are named and are status frames from the **mount's own microcontroller** rather than bike data: `AdcStatusFrame`, `CpuStatusFrame` (which reports the baud rate) and `GpioStatusFrame`. The frame layouts, the signal-to-field mapping that produces `BikeData`, and the `LinHandshake` were **not decoded**.

## Handlebar controller

Handlebar input reaches Android as ordinary `KeyEvent`s (`ILinKeyEventCallback`). The controller type is reported in the data stream: `HandlebarType` is `Handlebar_MMC` (the multi-controller wheel) or `Handlebar_5Way` (the older five-way switch).

Which screen the wheel drives is arbitrated with `MmcFocus`:

| `MmcFocus` | Value |
|---|---|
| `MMC_FOCUS_NO_REQUEST` | 0 |
| `MMC_FOCUS_NAVIGATOR` | 1 |
| `MMC_FOCUS_INSTRUMENT_CLUSTER` | 2 |

and a request priority (`MmcFocusPriority`): `PRIORITY_CRN_DEFAULT` 0, `_INITIAL` 1, `_INCOMING_CALL` 2, `_DIALOG` 3, `_MENU` 4, `_MENU_VIA_FAVORITE_BTN` 5. The `CRN` in these names is the Connected Ride Navigator. A pop-up currently on the cluster is reported as `DisplayPopupInstrumentCluster` (`noPopup`, `ccmPopup`, `dialogPopup`, `eCallPopup`, `menuPopup`, `reversePopup`, `navigationPopup`, `menuOpenFavoritePopup`). This is the LIN-level counterpart of the `MmcFocus` message in the [Wi-Fi bootstrap](02-session-and-wifi.md).

`PassKeyResult` (`NOT_ACCEPTED`, `ACCEPTED`, `RESERVED`, `SIGNAL_INVALID`) belongs to a pass-key exchange, and the data stream carries a `btPin` field, which suggests the cluster hands the Bluetooth pairing PIN over LIN (inferred, not traced).

## Bike data

Bike data is a JSON document (`kotlinx.serialization`) with 45 elements, in this order:

`ts`, `tsn`, `engSpeed`, `engTemp`, `vehicleSpeed`, `avgSpeed`, `vehicleSpeedRear`, `lean`, `leanMin`, `leanMax`, `outTemp`, `fuelLevel`, `tpFront`, `tpRear`, `avgConsRange`, `avgCons1`, `avgCons2`, `curCons`, `trip1`, `trip2`, `tripAuto`, `totalMileage`, `range`, `absType`, `vin7`, `serviceDate`, `serviceRange`, `dispBrightness`, `absStatus`, `ascStatus`, `gear`, `throttleGripAngle`, `battVolt`, `warnRed`, `warnYellow`, `fuelWarn`, `oilLevel`, `ignition`, `lonAcc`, `lonAccMin`, `lonAccMax`, `popupIcc`, `btPin`, `kombiType`, `handlebarType`.

Enumerations used by it (names as shipped): `AbsStatus` (deactivated, active, malfunction, notInitialized, readyToUse, fallbackMode, corneringBrakeMalfunction), `AscStatus` (deactivated, controlActive, malfunction, notInitialized, readyToUse, adaptionActive), `Gear` (reverse, reverseInactive, neutral, first ... sixth), `IgnitionStatus` (off, on), `KombiType` (`bKombi2`, `unknown`), `OilLevel` (ok, notOk), `WarningLight` (off, blinking, on), `FuelLevelWarningLight` (off, on). Resettable values (`BikeDataResetType`): `TRIP1`, `TRIP2`, `LEAN_ANGLE_MIN_MAX`, `LONGITUDINAL_ACCELERATION_MIN_MAX`.

Complete machine-readable tables are in [`data/lin.json`](../data/lin.json).

## Cradle BLE

The phone cradle is a Bluetooth LE device (Nordic BLE library, with an authentication challenge). Two generations of GATT layout are present, each one service and six characteristics:

| Role in the app's code | Gen 1 | Gen 2 |
|---|---|---|
| Service | `0000cade-0000-1000-8000-00805f9b34fb` | `00002bde-0000-1000-8000-0242ac130003` |
| Characteristic | `0000cd0e-…-00805f9b34fb` | `00002d0e-…-0242ac130003` |
| Characteristic | `0000cd1e-…` | `00002d1e-…` |
| Characteristic (software-update notifications) | `0000cd2e-…` | `00002d2e-…` |
| Characteristic | `0000cd3e-…` | `00002d3e-…` |
| Characteristic | `0000cdae-…` | `00002dae-…` |
| Characteristic (command / data writes) | `0000cdce-…` | `00002dce-…` |

Two roles are inferred from the code that touches the characteristic (software update notification, command writes); the others are not assigned. The module decodes device information and software-update traffic; the bike-data path over BLE was not located. Nothing about payload formats is established.

## Why this matters

- It explains how the **Navigator gets its bike data and wheel input**: a UART on the cradle contacts, handled by the app's own LIN service, with wheel events delivered to Android as key events.
- On a device that runs this app stack, the wheel can be consumed as ordinary key events, which is relevant for any projection or head-unit application on it.
- A phone without a navigator can get the same data through the cradle's BLE bridge.

Open questions are in [status](status.md).
