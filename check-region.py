"""Checks that a region can be used for routing.

check-region.py <region-folder>                      files are complete
check-region.py <region-folder> <lat,lon> <lat,lon>  also finds a motorcycle route
check-region.py --write-manifest <folder> <id> <map.osm.pbf>
"""
import datetime
import json
import pathlib
import sys
import tarfile
import tempfile

BUILDER = "3.9.1"


def edition(now):
    """With the time, so that a second build on the same day counts as newer."""
    return now.strftime("%Y-%m-%dT%H%M")


def without_heights(tar):
    """The tiles with roads that say they have no heights."""
    from valhalla.baldr import GraphTileHeader

    missing = []
    with tarfile.open(tar) as archive:
        for tile in archive:
            if tile.name.endswith(".gph"):
                header = GraphTileHeader.from_bytes(archive.extractfile(tile).read(4096))
                # After the heights, the engine adds tiles without any road of their own, such as on a lake.
                if header.directededgecount and not header.has_elevation:
                    missing.append(tile.name)
    return missing


def write_manifest(folder, region_id, pbf):
    import osmium

    flat = without_heights(folder / "valhalla_tiles.tar")
    if flat:
        sys.exit(f"{len(flat)} road tiles have no heights, such as {flat[0]}")
    box = osmium.io.Reader(str(pbf)).header().box()
    if not box.valid():
        sys.exit("The map file does not say which area it covers")
    manifest = {
        "formatVersion": 1,
        "id": region_id,
        "created": edition(datetime.datetime.now(datetime.timezone.utc)),
        "builder": BUILDER,
        "tarBytes": (folder / "valhalla_tiles.tar").stat().st_size,
        "mapBytes": (folder / "map.pmtiles").stat().st_size,
        "placesBytes": (folder / "places.tsv").stat().st_size,
        "trailsBytes": (folder / "trails.tsv").stat().st_size,
        "heights": True,
        "bounds": {
            "minLat": box.bottom_left.lat, "minLon": box.bottom_left.lon,
            "maxLat": box.top_right.lat, "maxLon": box.top_right.lon,
        },
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")


def check(folder, points):
    manifest = json.loads((folder / "manifest.json").read_text())
    tar = folder / "valhalla_tiles.tar"
    if tar.stat().st_size != manifest["tarBytes"]:
        sys.exit("The tiles are incomplete")
    with tarfile.open(tar) as archive:
        tiles = sum(1 for m in archive if m.name.endswith(".gph"))
    if tiles == 0:
        sys.exit("The region has no road tiles")
    if "mapBytes" in manifest:
        picture = folder / "map.pmtiles"
        if not picture.exists() or picture.stat().st_size != manifest["mapBytes"]:
            sys.exit("The map picture is incomplete")
        with picture.open("rb") as file:
            header = file.read(127)
        # PMTiles version 3: the number of tiles is stored at byte 72.
        if header[:8] != b"PMTiles\x03" or int.from_bytes(header[72:80], "little") == 0:
            sys.exit("The map picture is damaged or empty")
    if "placesBytes" in manifest:
        places = folder / "places.tsv"
        if not places.exists() or places.stat().st_size != manifest["placesBytes"]:
            sys.exit("The list of places is incomplete")
        if not places.read_bytes().startswith((b"cafe\t", b"fast_food\t", b"fuel\t")):
            sys.exit("The list of places is damaged or empty")
    if "trailsBytes" in manifest:
        trails = folder / "trails.tsv"
        if not trails.exists() or trails.stat().st_size != manifest["trailsBytes"]:
            sys.exit("The list of unpaved roads is incomplete")
        if not trails.read_bytes().startswith((b"road\t", b"track\t")):
            sys.exit("The list of unpaved roads is damaged or empty")
    if not points:
        print(f"{tiles} tiles, OK")
        return

    import valhalla
    from valhalla.config import get_config

    with tempfile.TemporaryDirectory() as empty:
        actor = valhalla.Actor(get_config(tile_extract=str(tar), tile_dir=empty, verbose=False))
        try:
            answer = actor.route({
                "locations": [{"lat": lat, "lon": lon} for lat, lon in points],
                "costing": "motorcycle",
            })
        except Exception as error:  # the engine raises several unrelated types
            sys.exit(f"No route: {error}")
    summary = answer["trip"]["summary"]
    print(f"{summary['length']:.1f} km, {summary['time'] / 60:.0f} min")


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "--write-manifest":
        write_manifest(pathlib.Path(args[1]), args[2], args[3])
    elif len(args) in (1, 3):
        check(pathlib.Path(args[0]).resolve(), [tuple(map(float, p.split(","))) for p in args[1:]])
    else:
        sys.exit(__doc__)
