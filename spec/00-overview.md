# Overview

Everything here is unofficial and derived from public artifacts. See [status](status.md) for what is confirmed and [PROVENANCE](../PROVENANCE.md) for how it was obtained.

## Roles and naming

| Term | Meaning |
|---|---|
| **Cluster** | The motorcycle's TFT instrument cluster (also called head unit or ICC in the source). Hosts the *vehicle* side of every interface. |
| **Phone / app** | A smartphone running the BMW Motorrad Connected app. Hosts the *app* side of every interface. |
| `*_Vehicle` interfaces | Implemented by the cluster; the phone holds a proxy and calls them. |
| `*_App` interfaces | Implemented by the phone; the cluster holds a proxy and calls them. |

The cluster generation is expressed in the protocol as `ClusterType` (`IccA`, `IccB`, `IccLow`, `IccNext`, plus two reserved values). `IccB` was observed on a 6.5 inch cluster ([07](07-observed-on-a-cluster.md)); the other values are not mapped.

## Layers

```mermaid
flowchart TB
    subgraph L1[Bluetooth classic]
        A[RFCOMM / SPP service]
    end
    subgraph L2[Ice control channel]
        B[Ice protocol over RFCOMM]
        C[SessionFactory_Vehicle]
        D[MySpinICE session]
        E[RemoteHMI / NavigationView session]
        F[MotorbikeDataService session]
    end
    subgraph L3[Wi-Fi]
        G[Wi-Fi Direct or cluster access point]
    end
    subgraph L4[mySPIN]
        H[mySPIN session over TCP, or USB accessory]
        I[Screen frames and key events]
    end
    A --> B --> C
    C --> D
    C --> E
    C --> F
    D -- credentials --> G --> H --> I
```

1. **Bluetooth** carries an Ice connection. The phone appears as a phone: it must be paired and present the BMW service record. See [01-transport](01-transport.md).
2. **Ice** exposes a `SessionFactory`. The phone asks it for up to three sessions: a *data* session (vehicle data), an *HMI* session (menus and turn-by-turn on the cluster's own UI), and a *mySPIN* session (Wi-Fi bootstrap for projection). See [02-session-and-wifi](02-session-and-wifi.md).
3. The **mySPIN Ice session** negotiates Wi-Fi (the cluster either runs an access point or a Wi-Fi Direct group) and hands the phone the credentials.
4. A **mySPIN** connection then runs over the Wi-Fi link (or a USB accessory link) and carries screen frames and input. See [03-mySPIN](03-mySPIN.md).

Layers 2's HMI and data sessions work over Bluetooth alone; they do not need Wi-Fi. See [04](04-navigation-and-hmi.md) and [05](05-vehicle-data.md).

## What the cluster's Ice API exposes

| Interface | Direction | Purpose |
|---|---|---|
| `SessionFactory_Vehicle` / `_App` | phone to cluster / cluster to phone | Create and destroy sessions, query properties and logistic data |
| `MySpinICE_Vehicle` / `_App` | both | Wi-Fi bootstrap and focus for mySPIN |
| `RemoteHMI_Vehicle` / `_App` | both | Remote menu model rendered by the cluster |
| `NavigationView_Vehicle` / `_App` | both | Turn-by-turn guidance on the cluster |
| `MotorbikeDataService_Vehicle` / `_App` | both | Subscribe to bike data |
| `Debug_Vehicle` / `_App` | both | Debug hooks (route optimization, simulated position) |

The complete operation list is in the [generated reference](reference.md) and the [Slice file](../slice/ConnectedRide.ice).
