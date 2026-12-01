# Vehicle data service

A phone can subscribe to bike data over the Bluetooth Ice channel. **[app]** for the interface; the 6.5 inch cluster behaviour is **[3p]** (open-connected-tft).

## Session

`SessionFactory_Vehicle.createDataSession(MotorbikeDataService_App* app, ByteSeq policy)` returns a `MotorbikeDataService_Vehicle*`.

| Operation (cluster) | Purpose |
|---|---|
| `get(MotorbikeData mask)` | One-shot read of the fields present in the mask |
| `getSubscriptionStatus()` | What is currently subscribed |
| `subscribe(MotorbikeData)` / `unsubscribe(MotorbikeData)` | Start or stop updates for the fields present |
| `set(MotorbikeData)` | Write fields (not all are writable) |
| `setLscToken(ByteSeq)` | Token for the live-services connection |
| callback `MotorbikeDataService_App.notify(MotorbikeData)` | Pushed updates |

Each leaf value is a `Mutable*` class carrying an optional `UpdatePolicy{onChange, updateCycle, minUpdateCycle}` and an optional value. A request sets the fields it wants and, per field, how often to be notified. Failures raise `DataException` and its subtypes (`NotAuthorisedDataException`, `DataOutOfRangeException`, `InvalidUpdatePolicyException`).

## Data tree

`MotorbikeData` has four optional branches, each a class of optional leaves (tags in the [reference](reference.md)):

| Branch | Examples of fields |
|---|---|
| `system` | date and time, next service date and distance, live-services registration status |
| `energy` | energy level, ranges, consumption (combustion and electric), charging mode, state of charge |
| `riding` | speed, trips, total mileage, throttle, gear, engine speed, ABS and ASC state, damping and preload, heating levels, riding and driving mode, launch control, lap-trigger counters, audio source |
| `sensors` | outside and engine temperature, accelerations, banking angle, brake and tyre pressures, oil level and temperature, lift-off detection |

Units are separate types (`Kmh`, `Km`, `Bar`, `Celsius`, `Percent`, `Rpm`, ...), so a value's unit is fixed by its type.

## Version drift

The open-connected-tft definition, written against a 2019 6.5 inch cluster, differs from the schema in this app: for example `LogisticBikeData` is a plain object with VIN and SA code strings there, and a class with optional members (`IccVersionSwp`, `VIN17`, `Cluster`, ...) here. The first eleven tags of `MotorbikeDataRiding` agree between the two. A client should negotiate by reading what the cluster returns, not assume either schema.
