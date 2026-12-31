# Switchback maps

Builds offline motorcycle maps from OpenStreetMap data: roads for routing, the map picture, places to
stop and unpaved roads. The Switchback app downloads them from the releases of this repository.

- **Build maps:** Actions > Build maps > Run workflow, with ids from `areas.json` or `all`. Every map is rebuilt once a month.
- **On your own computer:** `./build-region.sh europe/luxembourg luxembourg maps`

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the
[Open Database License](https://opendatacommons.org/licenses/odbl/). Extracts by
[Geofabrik](https://download.geofabrik.de), map pictures by [Protomaps](https://protomaps.com).
