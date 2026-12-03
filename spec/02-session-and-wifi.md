# Sessions and the mySPIN Wi-Fi bootstrap

Evidence tags: **app** = read in the decompiled BMW Motorrad Connected app (v5.9), **3p** = reported by an independent public implementation, **inferred** = deduced.

## SessionFactory

The cluster publishes `SessionFactory_Vehicle`; the phone publishes `SessionFactory_App`. Operations of `SessionFactory_Vehicle` **[app]**:

| Operation | Returns | Purpose |
|---|---|---|
| `getProperties()` | `SessionFactoryProperties` | The vehicle identity: `VehicleType` and a byte sequence (32 bytes on the cluster that was tested, see [07](07-observed-on-a-cluster.md)) |
| `getLogisticBikeData()` | `LogisticBikeData` | VIN, SA codes, hardware and software versions, motorbike type, ... |
| `createMySpinICESession(MySpinICE_App* app, ByteSeq p1)` | `MySpinICE_Vehicle*` | Start the mySPIN Wi-Fi bootstrap session |
| `createHMISession(Ice::Identity, string, ByteSeq, out Locale)` | `RemoteHMI_Vehicle*` | Start a menu / navigation session; the phone's HMI identity is passed explicitly and the cluster returns its locale as an out parameter |
| `createDataSession(MotorbikeDataService_App* app, ByteSeq policy)` | `MotorbikeDataService_Vehicle*` | Start a vehicle data session |
| `destroyMySpinICESession`, `destroyHMISession`, `destroyDataSession` | | End a session |

The `ByteSeq` argument of the create operations is not interpreted by the app logic that was read; the data session documents it as a policy blob. Exceptions `NotAuthorisedException`, `SessionExistsException` and `AuthenticationFailedException` exist.

## The MySpinICE envelope

`MySpinICE_Vehicle` (cluster) has `getMySpinICEveh` and `setMySpinICEveh`; `MySpinICE_App` (phone) has `getMySpinICEapp` and `setMySpinICEapp`. All four carry one struct, `MySpinICEmsg` **[app]**:

```
MessageID msgId;  string sessionId;  long val0..val4;  string str0..str4;
```

Encoded in that order. [`data/messages.json`](../data/messages.json) lists all 13 `MessageID` values with direction, operation and field use; [`myspin_ice.py`](../src/connectedride/myspin_ice.py) encodes and decodes them.

## Handshake as the app performs it

```mermaid
sequenceDiagram
    participant C as Cluster (MySpinICE_Vehicle)
    participant P as Phone (MySpinICE_App)
    P->>C: createMySpinICESession(app proxy)
    C->>P: getMySpinICEapp(Hello, val0 = cltWlanState)
    P-->>C: reply Hello: str0 = session id, str1 = "Android" / "IPhone"
    C->>P: setMySpinICEapp(HelloAck, sessionId)
    P->>C: setMySpinICEveh(CountryCode, str0 = country)
    C->>P: setMySpinICEapp(ClusterWlanState, val0 = BTConnected_WlanEnabled)
    P->>C: getMySpinICEveh(WlanCredentialsP2P)  or  (WlanCredentialsAP)
    C-->>P: reply: str0 = device name / SSID, str4 = PIN / passphrase
    P->>C: setMySpinICEveh(PhoneWlanState, val0 = Connected)
    Note over P,C: mySPIN session now runs over Wi-Fi
    P->>C: setMySpinICEveh(MmcFocus, val0 = AppHasFocus)
```

Which steps were read in the app and which are inferred:

| Step | Evidence |
|---|---|
| Phone creates the session and holds a `MySpinICE_Vehicle` proxy | app |
| Cluster's Hello handled by the phone's `getMySpinICEapp`; reply carries the session id and the phone type string | app |
| Session id is checked on every non-Hello message; a Hello is accepted only when no session exists | app |
| Country code sent with `setMySpinICEveh`, then the app waits for the cluster to report Wi-Fi enabled | app |
| `ClusterWlanState` and `ClusterWlanError` arrive via the phone's `setMySpinICEapp` and update its state | app |
| Credentials fetched with `getMySpinICEveh`; P2P reply fields are `DeviceName` and `Pin`, AP reply fields are `SSID` and `Passphrase` | app (field names appear in the app's own log output) |
| Phone reports its Wi-Fi state and errors with `setMySpinICEveh` | app |
| Focus request sent with `setMySpinICEveh` | app |
| Exact ordering between CountryCode, the cluster's state reports and the credentials request | inferred |
| Meaning of `HelloAck` beyond the session check | inferred |
| `PhoneMySpinState`, `PhoneType`, `BundleId` | defined but never used in app v5.9 |

## Wi-Fi state machines

`cltWlanState` (cluster, carried in `val0` of `ClusterWlanState` and of the Hello request):

| Value | Name |
|---|---|
| 0 | `Base` |
| 1 | `BTDisconnected` |
| 2 | `BTConnected` |
| 3 | `BTConnected_WlanDisabled` |
| 4 | `BTConnected_WlanDisabed_ConfigureWlan` (spelling as shipped) |
| 5 | `BTConnected_WlanEnabled` |
| 6 | `BTConnected_WlanEnabled_Connected` |
| 7 | `BTConnected_WlanEnabled_WrongWlan` |
| 8 | `BTConnected_WlanEnabled_Unauthorised` |
| 9 | `BTConnected_WlanEnabled_NotPaired` |

`phWlanState` (phone): `Disabled` 0, `Disabled_NoPermissions` 1, `Enabled` 2, `Enabled_NoPermissions` 3, `Connected` 4, `Connected_Unknown` 5.
Errors (`cltWlanError`, `phWlanError`): none 0, wrong Wi-Fi 1, not paired 2, unauthorised 3, not connected 4.
`MmcFocusRequest`: `ClusterHasFocus` 0, `AppHasFocus` 1. `phMySpinState`: `PhoneUnlocked` 0, `PhoneLocked` 1, `ConnectionOK` 2, `ConnectionNotOK` 3.

## Two Wi-Fi modes

| Mode | Message | Cluster role | Reply |
|---|---|---|---|
| Wi-Fi Direct | `WlanCredentialsP2P` | group owner | device name, WPS PIN |
| Access point | `WlanCredentialsAP` | access point | SSID, passphrase |

Third-party work implements only Wi-Fi Direct. Which cluster generations offer which mode is not established.
