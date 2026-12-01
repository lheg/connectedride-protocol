# mySPIN: projection over Wi-Fi or USB

Once the Ice bootstrap has produced Wi-Fi credentials, the phone joins the cluster's network and opens a **mySPIN** connection. mySPIN is Bosch's phone-integration protocol. In its vocabulary the **phone is the server** (the app identifies itself as "mySPIN Android Server") and the **head unit is the client**: `Client...` packets travel from the cluster to the phone and `Server...` packets from the phone to the cluster.

Tags: **app** = read in the BMW Motorrad Connected app (v5.9); **3p** = reported by an independent public implementation (pi-carplay-motorrad); **gap** = not established.

## Protocol generations **[app]**

The app contains one stack per generation (`MySpinStackV10x`, `V11x`, `V12x`, `V20x`) plus a handshake stack that negotiates which one to use. The version is a major/minor/build triple (`ProtocolVersion`). The head-unit family is reported as an `IviType`: `UNKNOWN`, `NGI`, `NLI`, `PCV`, `MLA`, `BRP`, `CHERY`, `BSOT`.

Generation 1.0 has no navigation initiation. From 1.1 on, `NavigateTo` and `InitiatePhoneCall` are optional capabilities of the head unit; the phone refuses the operation when the capability is missing.

## Packet vocabulary **[app]**

Names are taken from the app's own packet-type-to-label helper for each generation (`PacketUtilV*.pts`). An empty cell means that generation's helper does not name the id; it is not proof the id is unused. Direction follows from the prefix: `Client` from the cluster, `Server` from the phone.

| Id | 1.0 | 1.1 | 1.2 | 2.0 |
|---|---|---|---|---|
| 14 |  | `ServerInit` | `ServerInit` |  |
| 21 |  | `SetPixelFormat` | `SetPixelFormat` | `SetPixelFormat` |
| 22 |  | `PixelFormatAcknowledge` | `PixelFormatAcknowledge` | `PixelFormatAcknowledge` |
| 23 |  | `OverrideCompression` | `OverrideCompression` | `OverrideCompression` |
| 24 |  | `OverrideCompressionAcknowledge` | `OverrideCompressionAcknowledge` | `OverrideCompressionAcknowledge` |
| 25 |  | `FramebufferUpdateRequest` | `FramebufferUpdateRequest` | `FramebufferUpdateRequest` |
| 26 |  | `FramebufferUpdate` | `FramebufferUpdate` | `FramebufferUpdate` |
| 27 |  | `SetFrameSize` | `SetFrameSize` | `SetFrameSize` |
| 28 |  | `FrameSizeAcknowledge` | `FrameSizeAcknowledge` | `FrameSizeAcknowledge` |
| 31 |  | `SoftkeyEvent` | `SoftkeyEvent` | `SoftkeyEvent` |
| 33 |  | `TouchEvent` | `TouchEvent` | `TouchEvent` |
| 35 | `ClientState` |  |  |  |
| 36 | `ServerState` |  |  |  |
| 37 | `PositionInformation` |  |  |  |
| 42 |  | `BlockHealth` | `BlockHealth` |  |
| 67 |  |  | `ClientCustomData` | `ClientCustomData` |
| 68 |  |  | `ServerCustomData` | `ServerCustomData` |
| 69 |  |  | `ClientSettings` | `ClientSettings` |
| 70 |  |  | `ServerAppInfo` | `ServerAppInfo` |
| 71 |  |  |  | `ClientRequestAppIcon` |
| 72 |  |  |  | `ServerAppIcon` |
| 73 |  |  |  | `ClientStartApp` |
| 74 |  |  |  | `ServerAppStarted` |
| 128 |  | `Ping` | `Ping` | `Ping` |
| 129 |  | `PingAcknowledge` | `PingAcknowledge` | `PingAcknowledge` |
| 159 |  |  |  | `StreamControl` |
| 160 |  |  |  | `VideoData` |
| 161 |  |  |  | `OEMData` |
| 162 |  |  |  | `Request` |
| 163 |  |  |  | `Response` |
| 164 |  |  |  | `ScreenRequest` |
| 165 |  |  |  | `ScreenResponse` |
| 167 |  |  |  | `BinaryVehicleData` |

What changes between generations:

- **1.0** only names the state and position packets.
- **1.1 and 1.2** are framebuffer based: the cluster sends a `FramebufferUpdateRequest` and the phone answers with a `FramebufferUpdate` carrying an image in the negotiated compression. 1.2 adds custom data (handlebar keys travel as `ClientCustomData`), client settings and the app list (`ServerAppInfo`).
- **2.0** adds app icons and app start, and a **streaming** path: `StreamControl`, `VideoData`, `OEMData`, `Request`/`Response`, `ScreenRequest`/`ScreenResponse` and `BinaryVehicleData`. Framebuffer updates remain.

The packet header itself (the 9 byte `type, metadata, length` layout reported by third parties) is not named in the app helper; see below.

## Compression **[app]**

The cluster declares the compressions it supports as a bit mask in its client data, and can override the choice with `OverrideCompression`:

| Bit | Value | Name |
|---|---|---|
| none | 0 | None |
| 0 | 1 | JPEG |
| 1 | 2 | ZLIB |
| 2 | 4 | Uncompressed |
| 3 | 8 | H264 |
| all | 15 | All |

If compression has not been negotiated yet, the app falls back to JPEG. H264 is the compression of the 2.0 streaming path. Which clusters declare which bits is not known.

## Input capabilities **[app]**

The 2.0 client data also carries a focus-control capability and the cluster's **non-touch input configuration**. The app knows key mapping tables for a 4-way arrow set, two 2-way arrow variants and a **knob** (`[20, 21]`); the numbers are mySPIN softkey codes, not Android key codes.

## Transports **[app]**

| Transport | Details |
|---|---|
| Network (`NET`) | TCP to the cluster after Wi-Fi is up; the connect timeout is 30000 ms. The cluster announces its endpoint as JSON on UDP port 8158 **[3p]** |
| USB accessory (`AOAP`) | Android Open Accessory; the app reads with a 16384 byte buffer. The manifest's accessory filter is empty, so acceptance is decided at runtime; the manufacturer, model and version strings a head unit presents are **not** in the app resources **[gap]** |

## Packet framing **[3p]**

pi-carplay-motorrad reports little-endian packets `type u8 | metadata i32 | length i32 | payload` (9 byte header, payload up to 8 MiB). That header layout is **not** corroborated by the app's helper, which only names types. Where the two sources overlap, the ids agree:

| Id | App name | pi-carplay-motorrad name |
|---|---|---|
| 21, 22 | SetPixelFormat, PixelFormatAcknowledge | SetPixelFormat, Ack |
| 23, 24 | OverrideCompression, ...Acknowledge | SetCompression, Ack |
| 25 | FramebufferUpdateRequest | FrameRequest |
| 26 | FramebufferUpdate | Frame |
| 35, 36 | ClientState, ServerState | ClientState, ServerState |
| 67 | ClientCustomData | CustomData (handlebar keys) |
| 70, 73, 74 | ServerAppInfo, ClientStartApp, ServerAppStarted | same |
| 128, 129 | Ping, PingAcknowledge | Ping, Pong |

Disagreements in naming only: id 68 is `ServerCustomData` in the app, 164 is `ScreenRequest` and 165 `ScreenResponse`; the third-party names for those differ. Their remaining ids (11, 12, 14, 17, 18, 54, 55, 61, 69, 168) are partly named by the app (14 `ServerInit`, 69 `ClientSettings`) and otherwise unnamed there.

## What this means for projection

The phone-side stack is a *server*: it renders an app to a virtual display and pushes frames to whichever cluster requests them. A project that reproduces this server side can project arbitrary content, which is how the CarPlay and Android Auto bridges for the 10.25 inch cluster work. Generation 2.0's streaming and H264 path is a candidate for much higher frame rates than JPEG framebuffer updates; whether any cluster on a given bike negotiates it is a property of that cluster and is untested. See [status](status.md).
