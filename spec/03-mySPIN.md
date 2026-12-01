# mySPIN: projection over Wi-Fi or USB

Once the Ice bootstrap has produced Wi-Fi credentials, the phone joins the cluster's network and opens a **mySPIN** connection. mySPIN is Bosch's phone-integration protocol; BMW's Connected app embeds the phone-side ("server") implementation, and the cluster contains the display-side implementation.

Tags: **app** = seen in the BMW Motorrad Connected app (v5.9); **3p** = reported by an independent public implementation (pi-carplay-motorrad); **gap** = not established.

## Protocol versions **[app]**

The app contains one stack per protocol generation, selected after a handshake stack negotiates the version:

| Stack class | Notes from the app's own messages |
|---|---|
| `MySpinStackV10x` | no navigation initiation ("initiateNavigation is not supported by this mySPIN protocol version"); phone-call capability can be absent |
| `MySpinStackV11x` | navigation (`NavigateTo`) and phone-call (`InitiatePhoneCall`) are capabilities the cluster may lack |
| `MySpinStackV12x` | same capability gating |
| `MySpinStackV20x` | same capability gating |

During the handshake the stack rejects every other operation. The phone-side surface that exists once connected, from the handshake stack's method names, is: request and release a screen, send frames, handle key events, send app icons, app launch status, launcher app state and a whitelist of apps, audio focus requests, Bluetooth information, OEM data (start, stop, send), vehicle-data filter, voice control request and resign, push-to-talk availability, initiate navigation, initiate phone call, phone call begin and end, and maximum screen size.

## Transport

| Transport | Evidence |
|---|---|
| Wi-Fi: the cluster announces its endpoint as JSON on UDP port 8158; the phone then opens a TCP connection | 3p |
| USB accessory (AOAP): the app declares `android.hardware.usb.accessory`, registers for `USB_ACCESSORY_ATTACHED`, and contains `AccessoryConnector`, `AccessoryValidator` and an `AoapProxyActivity` | app |

The manifest's accessory filter is **empty** (no manufacturer or model is matched there), so accepting an accessory is decided at runtime by `AccessoryValidator`. The manufacturer, model and version strings that a head unit presents during the Android Open Accessory handshake are **not in the app resources** and remain a gap.

## Packet framing and types **[3p]**

pi-carplay-motorrad reports little-endian packets `type u8 | metadata i32 | length i32 | payload` (header 9 bytes, payload up to 8 MiB) with this vocabulary. This table has **not** been cross-checked against the app's own stacks.

| Type | Name | Type | Name |
|---|---|---|---|
| 1 | ClientVersion | 54 | SubscribeVehicleData / ScreenResponse (context dependent) |
| 2 | VersionAccepted | 55 | VehicleData |
| 11 | ClientInit | 61 | VoiceSupport |
| 12 | ClientInitAck | 67 | CustomData (handlebar keys, kind 5) |
| 14 | ServerInit | 68 | PhoneTime / AppGrant |
| 17 | ClientReady | 69 | Language |
| 18 | ServerReady | 70 | ServerAppInfo |
| 21 / 22 | SetPixelFormat / Ack | 73 | ClientStartApp |
| 23 / 24 | SetCompression / Ack (JPEG = 1) | 74 | ServerAppStarted |
| 25 | **FrameRequest** | 128 / 129 | Ping / Pong |
| 26 | **Frame** (one JPEG) | 164 | ScreenRegistered |
| 35 / 36 | ClientState / ServerState | 168 | ScreenPing |

The cluster drives the video: it sends a `FrameRequest` per screen and the phone answers each with one full-screen JPEG `Frame` (reported limit about 30 KB). Each navigation screen has its own `screen_id` and size.

## Frame compression **[gap]**

The app's native library `libmyspinnative.so` contains screen capture (OpenGL read-back) and a compression helper that calls zlib `compress2`. The third-party implementation sends JPEG. Which compression modes each cluster generation accepts, and which the app selects, is not resolved.

## What this means for projection

The phone-side stack is a *server*: it renders an app to a virtual display and pushes frames to whichever cluster requests them. A third-party project that reproduces this server side (frame, key and handshake handling) can project arbitrary content, which is how CarPlay and Android Auto bridges for the 10.25 inch cluster work. Whether a given cluster offers the mySPIN session at all is a property of that cluster, not of the phone; see [status](status.md).
