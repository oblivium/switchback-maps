"""Lists the fuel, toilets, food and other places to stop in an OpenStreetMap file.

build-places.py <map.osm.pbf> <places.tsv>

One place per line: kind, latitude and longitude in hundred-thousandths of a degree, name, opening hours.
A speed camera has the limit it checks in place of a name.
"""
import sys

import osmium

KINDS = {
    ("amenity", "fuel"): "fuel",
    ("amenity", "toilets"): "toilets",
    ("amenity", "fast_food"): "fast_food",
    ("amenity", "restaurant"): "restaurant",
    ("amenity", "cafe"): "cafe",
    ("tourism", "viewpoint"): "viewpoint",
    ("tourism", "hotel"): "hotel",
    ("tourism", "guest_house"): "hotel",
    ("tourism", "motel"): "hotel",
    ("highway", "speed_camera"): "speed_camera",
}
CLOSED_TO_RIDERS = {"private", "no", "customers"}


def position(place):
    if place.is_node():
        return place.location.lat, place.location.lon
    ring = [node for outer in place.outer_rings() for node in outer]
    lats, lons = [n.lat for n in ring], [n.lon for n in ring]
    return (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2


def clean(text):
    return " ".join(text.split())


def main(source, target):
    rows = []
    wanted = osmium.filter.TagFilter(*KINDS)
    places = osmium.FileProcessor(source).with_areas(osmium.filter.TagFilter(*KINDS)).with_filter(wanted)
    for place in places:
        # A building arrives as an outline and again as an area. Only the area is used.
        if not (place.is_node() or place.is_area()):
            continue
        tags = place.tags
        if tags.get("access") in CLOSED_TO_RIDERS:
            continue
        kind = next(kind for (key, value), kind in KINDS.items() if tags.get(key) == value)
        lat, lon = position(place)
        name = tags.get("name") or tags.get("brand") or tags.get("operator") or ""
        if kind == "speed_camera":
            name = tags.get("maxspeed", "") if tags.get("maxspeed", "").isdigit() else ""
        rows.append((kind, round(lat * 1e5), round(lon * 1e5), clean(name), clean(tags.get("opening_hours", ""))))
    rows.sort()
    with open(target, "w", encoding="utf-8") as file:
        file.writelines("\t".join(map(str, row)) + "\n" for row in rows)
    print(f"{len(rows)} places")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
