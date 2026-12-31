"""Lists the unpaved roads and tracks that motorcycles may use, for off-road rides.

build-trails.py <valhalla_tiles.tar> <trails.tsv>

Reads the finished road tiles, so the list agrees with what the route engine allows. One stretch per
line: "road" or "track", length in metres, then its points, each latitude and longitude in
hundred-thousandths of a degree, separated by tabs.
"""
import collections
import math
import struct
import sys
import tarfile
import tempfile

Edge = collections.namedtuple("Edge", "kind meters shape")

COMPACTED, IMPASSABLE = 3, 7
KINDS = {0: "road", 3: "track", 10: "road"}  # road, track, living street
MOTORCYCLE = 1024
EDGE_BYTES, NODE_BYTES, TRANSITION_BYTES = 48, 32, 8

SHORTEST, LONGEST = 400, 4000  # metres
SPACING = 350  # metres between the points that keep a route on the stretch
SHARPEST = 75  # degrees; beyond this it is a junction, not the same track


def unpack(data, offset):
    """Surface, use, access and length of one road piece. Fields as in Valhalla's directededge.h."""
    end, restrictions, road, access, size = struct.unpack_from("<5Q", data, offset)
    return {
        "forward": bool(end >> 61 & 1),
        "destination_only": bool(restrictions >> 62 & 1),
        "use": road >> 40 & 63,
        "surface": road >> 57 & 7,
        "both_ways": bool(access & MOTORCYCLE and access >> 12 & MOTORCYCLE),
        "meters": size >> 32 & 0xFFFFFF,
    }


def is_wanted(piece):
    # Each piece is stored once per direction.
    return (piece["forward"] and piece["both_ways"] and not piece["destination_only"]
            and COMPACTED <= piece["surface"] < IMPASSABLE and piece["use"] in KINDS)


def distance(a, b):
    return math.hypot(b[0] - a[0], (b[1] - a[1]) * math.cos(math.radians(a[0]))) * 111195


def heading(a, b):
    return math.degrees(math.atan2((b[1] - a[1]) * math.cos(math.radians(a[0])), b[0] - a[0]))


def join(edges):
    """Joins pieces that lead straight on into stretches of at most LONGEST metres."""
    ends = collections.defaultdict(list)
    for index, edge in enumerate(edges):
        ends[edge.shape[0]].append((index, 0))
        ends[edge.shape[-1]].append((index, 1))

    def leaving(index, end):
        shape = edges[index].shape
        return heading(shape[0], shape[1]) if end == 0 else heading(shape[-1], shape[-2])

    onward = {}
    for meeting in ends.values():
        pairs = []
        for i, a in enumerate(meeting):
            for b in meeting[i + 1:]:
                if a[0] != b[0]:
                    turn = abs((leaving(*a) - leaving(*b) + 360) % 360 - 180)
                    if turn < SHARPEST:
                        pairs.append((turn, a, b))
        for _, a, b in sorted(pairs):
            if a not in onward and b not in onward:
                onward[a], onward[b] = b, a

    used, stretches = set(), []
    # Start at loose ends, so that a stretch is not cut in the middle. Loops have none and come last.
    starts = [(i, e) for i in range(len(edges)) for e in (0, 1) if (i, e) not in onward] + [(i, 0) for i in range(len(edges))]
    for index, end in starts:
        shape, meters, kinds = [], 0, collections.Counter()
        while index not in used:
            used.add(index)
            edge = edges[index]
            piece = edge.shape if end == 0 else edge.shape[::-1]
            shape += piece[1:] if shape else piece
            meters += edge.meters
            kinds[edge.kind] += edge.meters
            following = onward.get((index, 1 - end))
            if meters >= LONGEST:
                stretches.append((kinds.most_common(1)[0][0], meters, shape))
                shape, meters, kinds = [], 0, collections.Counter()
            if following is None:
                break
            index, end = following
        if shape:
            stretches.append((kinds.most_common(1)[0][0], meters, shape))
    return [s for s in stretches if s[1] >= SHORTEST]


def sample(shape):
    """Points along a stretch. None lies on its very end, where another road could be meant."""
    marks = [0.0]
    for a, b in zip(shape, shape[1:]):
        marks.append(marks[-1] + distance(a, b))
    margin = min(20.0, marks[-1] / 4)
    count = max(1, round((marks[-1] - 2 * margin) / SPACING))
    points, i = [], 0
    for n in range(count + 1):
        at = margin + (marks[-1] - 2 * margin) * n / count
        while i < len(marks) - 2 and marks[i + 1] < at:
            i += 1
        part = (at - marks[i]) / (marks[i + 1] - marks[i]) if marks[i + 1] > marks[i] else 0
        points.append(tuple(p + (q - p) * part for p, q in zip(shape[i], shape[i + 1])))
    return points


def read(tar):
    from valhalla.baldr import GraphId, GraphTileHeader
    from valhalla.baldr.utils.graph_utils import GraphUtils
    from valhalla.config import get_config

    header_bytes = GraphTileHeader.byte_size()
    with tempfile.TemporaryDirectory() as empty, tarfile.open(tar) as archive:
        graph = GraphUtils(get_config(tile_extract=str(tar), tile_dir=empty, verbose=False))
        for member in archive:
            if not member.name.endswith(".gph"):
                continue
            data = archive.extractfile(member).read()
            header = GraphTileHeader.from_bytes(data[:header_bytes])
            first = header_bytes + header.nodecount * NODE_BYTES + header.transitioncount * TRANSITION_BYTES
            tile = header.graphid
            for number in range(header.directededgecount):
                piece = unpack(data, first + number * EDGE_BYTES)
                if is_wanted(piece):
                    shape = [(round(lat, 6), round(lon, 6)) for lon, lat in graph.get_edge_shape(GraphId(tile.tileid(), tile.level(), number))]
                    if len(shape) > 1:
                        yield Edge(KINDS[piece["use"]], piece["meters"], shape)


def main(source, target):
    rows = []
    for kind, meters, shape in join(list(read(source))):
        points = [str(round(v * 1e5)) for point in sample(shape) for v in point]
        rows.append("\t".join([kind, str(meters), *points]))
    rows.sort()
    with open(target, "w", encoding="utf-8") as file:
        file.writelines(row + "\n" for row in rows)
    print(f"{len(rows)} unpaved stretches, {sum(int(r.split(chr(9))[1]) for r in rows) // 1000} km")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
