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

`MountWithKeys` and `MountWithLin` suggest cradle variants with and without handlebar-key and LIN support. The serial stream is read by a `LinFrameReader` (about 18 frame types, most with obfuscated names). Three are named and are status frames from the **mount's own microcontroller** rather than bike data: `AdcStatusFrame`, `CpuStatusFrame` (which reports the baud rate) and `GpioStatusFrame`. The framing and handshake are described next, and the frame layouts after that.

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

## Serial framing and handshake

Messages on the UART are wrapped as `DLE payload checksum DLE ETX`, that is `0x10`, the payload, one checksum byte, `0x10`, `0x03`. The checksum is the two's complement of the sum of the payload bytes, so payload plus checksum add up to zero modulo 256. Whether `0x10` inside a payload is escaped was not traced.

The link is brought up with one of two fixed handshakes, each with its own baud rate (`LinHandshake`):

| Variant | Baud rate | Payload | Framed |
|---|---|---|---|
| `ONE` | 9600 (`LowestSpeed`) | `0a 02 95 00` | `10 0a 02 95 00 5f 10 03` |
| `TWO` | 230400 (`HighestSpeed`) | `04 06 64 02 64 00 03 00 00` | `10 04 06 64 02 64 00 03 00 00 29 10 03` |

The app logs "first handshake failed or timed out" and "handshake was successful"; which variant it tries first and what the payload bytes mean were not traced. The values above are the shipped constants, not observed traffic.

## Serial frame layouts

A frame is a short byte array addressed by a one-byte **frame id**. The reader has two id sets, selected by `FrameMessageIdType`: `UART` (the mount's serial protocol) and `CAN` (the same data when the source is a CAN-based mount). Every decoder updates the shared bike-data record from its frame; an all-ones value (`0xFF`, or `0xFFF` for 12-bit fields) means "signal not available" and clears the field.

The tables below are generated mechanically by [`tools/extract_lin.py`](../tools/extract_lin.py) (ids, fields written, scale constants) and read by hand for the layouts marked. A **bit** `n` of a byte `b` is `(b >> n) & 1`.

| UART id | CAN id | Fields written | Scale constants in the code |
|---|---|---|---|
| 0 | 44 | `vin7`, `absType` | none |
| 1 | 32 | range, display brightness, rear wheel speed, longitudinal acceleration (and its min and max), ignition, handlebar type | 10, 0.125, 3.6 |
| 5 | 35 | lean angle (and min and max), front and rear tyre pressure, ABS status | 0.04394531, 90, 0.02 |
| 6 | 34 | engine temperature, engine speed, gear, throttle grip angle, ASC status, oil level | 0.75, 0.5, 18 |
| 7 | 41 | vehicle speed, average speed, battery voltage, yellow and red warning lights, fuel warning light, instrument-cluster pop-up | 3.6, 0.125, 0.1 |
| 8 | 33 | outside temperature, fuel level | 0.5, 40, 0.05 |
| 9 | 39 | four fuel consumption values | 0.1 |
| 10 | 37 | total mileage, automatic trip | none |
| 11 | 42 | service date, service range, Bluetooth pin, cluster type | none |
| 12 | 38 | trip 1, trip 2 | none |
| 4 | 20 | **handlebar keys** (see below) | |
| 13 | n/a | **focus and pass key** (see below) | |
| 28 (`0x1C`) | 28 | 8 raw bytes, opaque | |
| 3 | n/a | no decoder (id only; probably a keep-alive) | |

Layouts read in full:

| Frame | Field | Bytes and bits | Formula | Invalid |
|---|---|---|---|---|
| 7 | vehicle speed | 12 bits: `(b1 >> 4) \| (b2 << 4)` | `raw * 0.125 / 3.6` m/s (0.125 km/h per count) | `0xFFF` |
| 7 | average speed | 12 bits: `b0 \| ((b1 & 0xF) << 8)` | same | `0xFFF` |
| 7 | battery voltage | `b3` | `raw * 0.1` V | `0xFF` |
| 7 | pop-up | `b5 & 0xF` | `DisplayPopupInstrumentCluster` index | |
| 8 | outside temperature | `b0` | `raw * 0.5 - 40` degC | `0xFF` |
| 8 | fuel level | 12 bits: `b1 \| ((b2 & 0xF) << 8)` | `raw * 0.05` litres | `0xFFF` |
| 5 | lean angle | 12 bits: `b0 \| (b1 << 8)` (low 12) | `raw * 0.04394531 - 90` degrees | `0xFFF` |
| 5 | tyre pressure front, rear | `b3`, `b4` | `raw * 0.02` bar | `0xFF` |
| 5 | ABS status | `b2 & 7` | `AbsStatus` index | |
| 0 | `vin7` | `b0..b6` as characters | text; absent if `b0` is `0xFF` or `0` | |
| 0 | `absType` | `b7` | integer | `0xFF` |

| 9 | consumption: for range calculation, average 1, average 2, current | `b0`, `b1`, `b2`, `b3` | `raw * 0.1` L/100 km | `0xFF` |
| 6 | engine temperature | `b3` | `raw * 0.75 - 25` degC | `0xFF` |
| 6 | engine speed | 12 bits: `b0 \| ((b1 & 0xF) << 8)` | `raw * 5` rpm | `0xFFF` |
| 6 | gear | `(b1 >> 4) & 0xF` | index mapped onto `Gear` (values 0 to 8, `0xB` and `0xD` are used) | other |
| 6 | throttle grip angle | `b2` | `raw * 0.5 - 18` percent | `0xFF` |
| 6 | ASC status | `(b4 >> 4) & 7` | `AscStatus` index | |
| 6 | oil level | `b4 & 3` | `OilLevel` | |
| 1 | range | 12 bits: `(b3 >> 4) \| (b4 << 4)` | `raw * 1000` m | `0xFFF` |
| 1 | rear wheel speed | 12 bits: `b2 \| ((b3 & 0xF) << 8)` | `raw * 0.125 / 3.6` m/s | `0xFFF` |
| 1 | display brightness | `b5 & 0xF`, valid 0 to 10 | `raw / 10` | outside 0 to 10 |
| 1 | ignition | `(b1 >> 6) & 3` | the two `IgnitionStatus` values | other |
| 1 | handlebar type | `(b0 >> 4) & 3` | `HandlebarType` | other |
| 10 | total mileage | 24 bits: `b0 \| (b1 << 8) \| (b2 << 16)` | `raw * 1000` m | `0xFFFFFF` |
| 10, 12 | automatic trip (10, `b3..b5`); trip 1 (12, `b0..b2`); trip 2 (12, `b3..b5`) | 24 bits little endian | metres; the code multiplies by 100 on one side of a 99,999 threshold, which was not interpreted | `0xFFFFFF` |
| 11 | service range | `b3` | `raw * 100000` m | `0xFF` |
| 11 | service date | year: 12 bits `b0 \| ((b1 & 0xF) << 8)` (at least 2000); month: `b1 >> 4` (1 to 12); day: `b2` (1 to 31) | calendar date | any field out of range |
| 11 | Bluetooth pairing PIN | 20 bits: `b4 \| (b5 << 8) \| ((b6 & 0xF) << 16)` | 6-digit decimal text when 1 to 999,999; the value 1,000,000 selects the cluster type instead | |

Layouts still not transcribed: frame 28 (opaque), the handlebar-type variants of frame 4, and the exact value-to-enumerator mappings for gear, ABS/ASC status and oil level.

### Handlebar keys (UART id 4, CAN id 20)

| Where | Meaning |
|---|---|
| `b0` | **Wheel counter**, free running, `0xFF` when there is no signal. The difference to the previous value (with wrap-around handling) is emitted as that many `KEYCODE_DPAD_UP` (19) or `KEYCODE_DPAD_DOWN` (20) key events; a stale counter is reset after one second |
| `b3` bit 0, bit 1 | `KEYCODE_DPAD_LEFT` (21), `KEYCODE_DPAD_RIGHT` (22) |
| `b1` bit 7, 4, 5, 6 | custom key codes `0x3E9`, `0x3EA`, `0x3EB`, `0x3EC` (1001 to 1004) |
| `b2` bit 3, 2 | custom key codes `0x3ED`, `0x3EE` (1005, 1006) |
| `b2` bit 5, 4 and one more bit | `KEYCODE_VOLUME_UP` (24), `KEYCODE_VOLUME_DOWN` (25) and `KEYCODE_MENU` (82), only for one of the two `HandlebarType` values |

The set of keys depends on `HandlebarType` taken from the same bike-data record. If the type is unknown the reader logs "No signal found for handlebar". The branch details for the two handlebar types and the 2-bit states in `b3` bits 5:4 and 3:2 were not fully traced.

### Focus and pass key (UART id 13)

Ten **two-bit button states**: `b0` bits 1:0, 3:2, 5:4, 7:6; `b1` bits 1:0, 3:2, 5:4; `b2` bits 1:0, 3:2, 5:4. A field equal to 2 means active. Then `MmcFocus` from `b4` bits 7:6 (`0`, `1`, `2` in the enumeration's order; `3` is absent) and `PassKeyResult` from `b2` bits 7:6 (`3` means signal invalid, reported as absent). This is the wire form of the focus request described above.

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
