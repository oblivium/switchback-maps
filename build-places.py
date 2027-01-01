"""Lists the fuel, toilets, food and other places to stop in an OpenStreetMap file.

build-places.py <map.osm.pbf> <places.tsv>

One place per line: kind, latitude and longitude in hundred-thousandths of a degree, name, opening hours.
A speed camera has the limit it checks in place of a name, and a pass its height in place of opening hours.
"""
import re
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
ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "service"}
NOT_FOR_MOTORCYCLES = {"private", "no", "agricultural", "forestry", "agricultural;forestry", "delivery", "permit"}


def position(place):
    if place.is_node():
        return place.location.lat, place.location.lon
    ring = [node for outer in place.outer_rings() for node in outer]
    lats, lons = [n.lat for n in ring], [n.lon for n in ring]
    return (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2


def clean(text):
    return " ".join(text.split())


def is_open(road):
    """What is said about motorcycles counts more than what is said about all vehicles."""
    rules = (road.get(key) for key in ("motorcycle", "motor_vehicle", "vehicle", "access"))
    return next((rule not in NOT_FOR_MOTORCYCLES for rule in rules if rule), True)


def height(text):
    found = re.match(r"\d{1,4}(\.\d+)?(?= *m?$)", text)
    return str(round(float(found[0]))) if found else ""


def passes(source):
    """Passes with a name, on roads. Most in the Alps are on footpaths."""
    found = {}
    for place in osmium.FileProcessor(source, osmium.osm.NODE).with_filter(osmium.filter.TagFilter(("mountain_pass", "yes"))):
        if place.tags.get("name"):
            found[place.id] = (place.location.lat, place.location.lon, place.tags["name"], height(place.tags.get("ele", "")))
    on_roads = set()
    if found:
        roads = osmium.filter.TagFilter(*(("highway", kind) for kind in ROADS))
        for road in osmium.FileProcessor(source, osmium.osm.WAY).with_filter(roads):
            if is_open(road.tags):
                on_roads.update(node.ref for node in road.nodes if node.ref in found)
    return [("pass", round(lat * 1e5), round(lon * 1e5), clean(name), ele) for lat, lon, name, ele in map(found.get, on_roads)]


def main(source, target):
    rows = passes(source)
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
