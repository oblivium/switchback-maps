#!/usr/bin/env python3
"""Names the height files that the road tiles in a folder need.

list-heights.py <tiles-folder>

One per line, such as N46/N46E010: the square degree north and east of 46° N, 10° E.
"""
import pathlib
import sys


def squares(folder):
    for path in (folder / "2").rglob("*.gph"):
        # Level 2 has all the small roads, in squares of a quarter of a degree, numbered from the south-west.
        number = int("".join(path.relative_to(folder / "2").with_suffix("").parts))
        yield number // 1440 // 4 - 90, number % 1440 // 4 - 180


def main(folder):
    names = {(f"{'N' if lat >= 0 else 'S'}{abs(lat):02}", f"{'E' if lon >= 0 else 'W'}{abs(lon):03}") for lat, lon in squares(folder)}
    if not names:
        sys.exit(f"No road tiles in {folder}")
    print("\n".join(f"{north}/{north}{east}" for north, east in sorted(names)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(pathlib.Path(sys.argv[1]))
