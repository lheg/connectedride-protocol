<div align="center">

# connectedride-protocol

**Open documentation of the BMW Motorrad ConnectedRide cluster protocol**
Ice interfaces, message formats and state machines for the Bluetooth control channel and the mySPIN Wi-Fi bootstrap.

[![CI](https://github.com/lheg/connectedride-protocol/actions/workflows/ci.yml/badge.svg)](https://github.com/lheg/connectedride-protocol/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![ZeroC Ice](https://img.shields.io/badge/ZeroC%20Ice-Slice-orange.svg)](slice/ConnectedRide.ice)
![Status: research](https://img.shields.io/badge/status-research-yellow.svg)
![Unofficial](https://img.shields.io/badge/BMW%20%C2%B7%20Bosch-unofficial-lightgrey.svg)

[Specification](spec/00-overview.md) · [Slice file](slice/ConnectedRide.ice) · [Message table](data/messages.json) · [Status](spec/status.md) · [Contributing](CONTRIBUTING.md)

</div>

> [!IMPORTANT]
> Unofficial and unaffiliated with BMW, Bosch or Apple. Most of this is read from software; observations on one real 6.5 inch cluster are in [spec/07](spec/07-observed-on-a-cluster.md). Every claim is tagged with how it is known. Read [spec/status.md](spec/status.md) before building on it.

## Why

The screens on newer BMW Motorrad bikes talk to the **BMW Motorrad Connected** app over a small Ice-based protocol on Bluetooth, and use a second channel (mySPIN, over Wi-Fi or USB) for projection. Several hobby projects already bring CarPlay or Android Auto to those screens, but the control protocol only existed in scattered captures and source comments. This repository writes it down in a form that is easy to read, diff, test and build on.

## What is in here

| | |
|---|---|
| **[`slice/ConnectedRide.ice`](slice/ConnectedRide.ice)** | The `ConnectedRide` Slice module: 13 interfaces, 49 enumerations, 70 classes, 13 structs, 15 exceptions |
| **[`spec/`](spec/00-overview.md)** | Readable specification: layers, transport, session and Wi-Fi handshake, mySPIN, navigation and menu model, vehicle data, observations on a real cluster, open questions |
| **[`data/`](data)** | Machine-readable model (`model.json`), the control message table (`messages.json`), the LIN / cradle tables (`lin.json`) and the mySPIN vocabulary (`myspin.json`) |
| **[`src/connectedride/`](src/connectedride)** | Dependency-free Python: Ice wire codec, frame parser, a model-driven decoder for replies, the `MySpinICEmsg` envelope and message builders |
| **[`tools/`](tools)** | Extractors that regenerate the Slice file and data from your own copy of the app, and the reference generator |
| **[`tests/`](tests)** | Codec round-trips, consistency between code and data, extractor tests on synthetic input |

## The protocol in one picture

```mermaid
sequenceDiagram
    participant P as Phone (BMW Motorrad Connected)
    participant C as Cluster (TFT)
    P->>C: Bluetooth RFCOMM, Ice session
    P->>C: SessionFactory.createMySpinICESession
    C->>P: Hello (cluster Wi-Fi state)
    P-->>C: session id, phone type
    P->>C: CountryCode
    P->>C: WlanCredentialsP2P / WlanCredentialsAP
    C-->>P: device name or SSID, PIN or passphrase
    Note over P,C: join Wi-Fi, then mySPIN over TCP or USB
```

The cluster's session factory is addressed as `ConnectedRide/SessionFactory`, over Ice's standard Bluetooth transport (IceBT) on service UUID `c707050e-efae-1449-3913-c191e5bb32dc`. Three sessions hang off it: **MySpinICE** (Wi-Fi bootstrap for projection), **RemoteHMI / NavigationView** (menus and turn-by-turn drawn by the cluster itself, no Wi-Fi needed) and **MotorbikeData** (subscribe to speed, gear, tyre pressure and about sixty other values). Details in [spec/00-overview.md](spec/00-overview.md). A separate layer, covered in [spec/06-lin-and-cradle.md](spec/06-lin-and-cradle.md), describes how the Navigator and the phone cradle read the bike's LIN bus and the handlebar controller.

## Quick start

```bash
git clone https://github.com/lheg/connectedride-protocol
cd connectedride-protocol
python -m pip install -e ".[dev]"
pytest -q
python examples/message_codec.py
```

Build and parse a control message:

```python
from connectedride import ice, myspin_ice as m

msg = m.request_wlan_credentials_p2p("session-1")      # ask the cluster for Wi-Fi Direct credentials
wire = msg.encode()                                    # MySpinICEmsg in Ice encoding
assert m.MySpinICEmsg.decode(wire) == msg

frame = ice.build_request(ice.Request(1, "identity", "", [], "getMySpinICEveh", ice.NORMAL, {}, (1, 1), wire))
print(ice.parse_header(frame).type_name)               # request
```

### Regenerate everything from the app

The repository contains no BMW or Bosch files. To reproduce or update the Slice file and data from a copy of the app you installed yourself:

```bash
apktool d com.bmw.ConnectedRide.apk -o app-smali
python tools/extract_slice.py app-smali      # writes slice/ConnectedRide.ice and data/model.json
python tools/extract_lin.py app-smali        # writes data/lin.json
python tools/extract_myspin.py app-smali     # writes data/myspin.json
python tools/gen_reference.py                # writes spec/reference.md
```

See [PROVENANCE.md](PROVENANCE.md) for the method and its limits.

## Confidence

| Area | How it is known |
|---|---|
| Interfaces, types, enumerator values, optional tags | Reconstructed from the app's generated stubs (v5.9) |
| `MySpinICEmsg` layout, message ids, field use for hello, credentials, state, focus | Read in the app's code paths |
| Ice framing | Public Ice specification, unit-tested |
| Ice transport, endpoint format, session factory identity, cluster-recognition UUIDs | Read in the app |
| LIN link, mount types, baud rates, bike-data schema, handlebar focus | Structure read in the app; frame layouts not decoded |
| mySPIN packet vocabulary, compression, head-unit types | Read in the app; ids agree with the third-party table |
| Class of device, mySPIN 9 byte header | Independent public projects ([see below](#related-work)); not corroborated by the app |
| Behaviour on real clusters | One 6.5 inch cluster observed ([spec/07](spec/07-observed-on-a-cluster.md)); other clusters **not yet verified**, help wanted |

Which clusters implement which interfaces, the LIN frame layouts and the mySPIN wire layer are open questions, listed in [spec/status.md](spec/status.md).

## Repository layout

```text
slice/           ConnectedRide.ice                generated Slice module
spec/            00-overview ... 07-observed-on-a-cluster hand-written, reference.md generated
data/            model.json, messages.json, lin.json, myspin.json
src/connectedride/                                ice.py, ice_decode.py, myspin_ice.py
tools/           extract_slice.py, extract_lin.py, extract_myspin.py, gen_reference.py
tests/           pytest suite
examples/        runnable examples
```

## Contributing

Captures from your own bike, confirmation on a particular cluster, and the unresolved items in [spec/status.md](spec/status.md) are the most useful contributions. Guidelines, including what must never be committed, are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Legal and scope

This is interoperability documentation produced by analysing software the author installed legitimately. It contains no BMW, Bosch or Apple code, assets, credentials or firmware; the Slice file describes interface declarations, and the extractor is original code. Do not use it to bypass safety systems, and do not interact with a motorcycle while riding. BMW, Motorrad, ConnectedRide, Bosch, mySPIN and Apple are trademarks of their respective owners and are used here only to identify the systems described. Regulations on reverse engineering differ by jurisdiction; check yours.

## Related work

- [pi-carplay-motorrad](https://github.com/macgaver/pi-carplay-motorrad): wireless CarPlay on the 10.25 inch screen using a Raspberry Pi
- [open-connected-tft](https://github.com/vandelayautollc/open-connected-tft): the Bluetooth protocol on a 6.5 inch cluster, with a data-service client
- [MOTO-HUB](https://github.com/vincenzobpt/MOTO-HUB): Android Auto and screen mirroring on mySPIN/EasyConn motorcycle dashboards

## License

[MIT](LICENSE)
