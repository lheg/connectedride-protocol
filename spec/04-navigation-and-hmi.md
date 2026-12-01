# Remote HMI and turn-by-turn navigation

These two interfaces let a phone drive the cluster's **own** UI over the Bluetooth Ice channel, without Wi-Fi. Operation lists are in the [generated reference](reference.md); this page explains how they fit together. All of it is **[app]** unless stated.

## RemoteHMI: a menu model the cluster renders

The phone is the model, the cluster is the view.

| Direction | Operation | Meaning |
|---|---|---|
| cluster to phone (`RemoteHMI_App`) | `getHMIDescription()` | The HMI description: a UTF-8 **XML document** (see below) |
| | `getMenuItems(menuId, Range)` | A page of items of one menu |
| | `findMenuItem(menuId, itemId)` | Look up an item; returns an optional int (tag 1), absent if not found |
| | `activateMenuItem(menuId, index, out dict)` | Activate an item; returns an optional class instance (tag 1) and, as an optional out parameter (tag 2), a dictionary from int to class instance |
| | `setLocale(Locale)` | Language, units and date/time format |
| phone to cluster (`RemoteHMI_Vehicle`) | `invalidateMenu(menuId, MenuStatus)` | Tell the cluster a menu changed (title, item count, thumb index) |

Item types form a class hierarchy: `MenuItem` (id, separator), `TextItem` (text, optional subtext), `NonSelectableTextItem`, `SelectableTextItem` (enabled, optional action icon), `CheckboxItem`, `RadioButtonItem`, `CancelItem`, `SubMenuItem` (reference to another menu) and its popup variants `PopupSubMenuItem`, `AlertPopupSubMenuItem`, `InfoPopupSubMenuItem`, `DropDownSubMenuItem`. Menus are addressed by opaque byte ids and paged with `Range{offset, length}`; `ThumbIndexEntry` provides a nested alphabetical index.

The HMI session is created with `SessionFactory_Vehicle.createHMISession(identity, string, ByteSeq, out Locale)`.

## NavigationView: guidance on the cluster

`NavigationView_Vehicle` extends `RemoteHMI_Vehicle`. The phone pushes state; every operation is idempotent.

| Operation | Payload |
|---|---|
| `setRoutingState` | `RoutingState`: no destination, computing, recomputing, no route found, guidance active, destination reached |
| `setGuidingStep` | `GuidingStep`: `GS0_LifesignPhase` 10, `GS1_DirectionPhase` 20, `GS2_ComingRoadPhase` 30, `GS3_1_ApproximationPhase` 40, `GS3_2_TurningPhase` 50 |
| `setManeuver` | `ManeuverData`: number and index of maneuvers, `ManeuverType`, next road name and label, exit number and text, distance, position status, guiding step |
| `setPositionStatus` | `PositionStatus`: GPS position, road name and label, optional `RoutePosition` (distance to destination and maneuver, time to arrival, icon) |
| `setLaneAssistance` | sequence of `LaneInfo{status, direction}` |
| `setDestinationInformation` | `DestinationInformation{destinationName, destination}` |
| `setSpeedLimit` | optional integer (absent clears it) |
| `setTrafficStatus` | `TrafficStatus{delay, warning level}` |
| `setCancelOrSkipContent` | dialog texts for cancelling or skipping guidance |
| `requestManeuverAnnouncement` | `Start` or `Stop`: ask the app to speak a prompt |

Back channel `NavigationView_App`: `playNextManeuverAnnouncement`, `replyManeuverAnnouncement(reply, optional int)`, `routePopupActivated`, `stopRouteGuidance`.

`ManeuverType` values start at 1001 (`Undefined`) and are not contiguous with `GuidingStep`; see the reference for the full list. Enumerations are encoded by their wire value, not their position.

## The HMI description document **[app]**

`getHMIDescription` returns UTF-8 XML written by the app with an `XmlSerializer`. The part of its structure that was read from the builder code:

```xml
<?xml version="1.0" encoding="UTF-8" standalone="true"?>
<app>
  <RHMIApp name="..." category="..."
           xmlns="http://www.bmw-motorrad.com/ConnectedRide"
           xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
    <menus refMainMenuId="...">
      <menu id="..."> ... </menu>
      ...
    </menus>
  </RHMIApp>
</app>
```

`name` and `category` are the app's name and category (the navigation app is registered under the category `navigation`). `refMainMenuId` names the menu shown first; each `menu` is keyed by an id and the app logs an error if a menu is added after the app has started. Other element and attribute names that occur in the same builder are `items`, `menuItems`, `menuId`, `menuItemId`, `listRange`, `onAppStopped` and a locale block with `language`, `dateTimeFormats` and `units`; their nesting was not reconstructed. The menu contents themselves are fetched separately with `getMenuItems`.

## What is not known

- The complete schema of the description document: the full nesting of `menu`, `items` and the locale block, the menu id encoding, and why the pi-carplay-motorrad project finds that the cluster rejects synthetic menus (the document may be validated against a schema the cluster holds).
- The concrete class of the instances returned by `activateMenuItem` (the Slice file declares them as `Object`; they are most likely `MenuItem` subclasses).
- Which `ClusterType` values correspond to which physical clusters, and which of them accept an HMI session.
