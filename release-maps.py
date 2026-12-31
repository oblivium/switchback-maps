#!/usr/bin/env python3
"""Helps to put maps on GitHub. Used by .github/workflows/build-maps.yml.

release-maps.py areas <ids or "all">        the areas to build, as JSON
release-maps.py entry <region-folder> <url> one map for the list, its files being at <url>/
release-maps.py list <folder>               the list of maps, from the entries in a folder
"""
import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
LARGEST = (2 << 30) - 1  # GitHub takes files under 2 GiB

spec = importlib.util.spec_from_file_location("serve_maps", HERE / "serve-maps.py")
serve_maps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve_maps)


def areas(wanted):
    known = json.loads((HERE / "areas.json").read_text())
    if wanted.split() == ["all"]:
        return known
    unknown = set(wanted.split()) - {area["id"] for area in known}
    if unknown or not wanted.split():
        sys.exit(f"Not in areas.json: {', '.join(sorted(unknown)) or 'nothing was asked for'}")
    return [area for area in known if area["id"] in wanted.split()]


def entry(folder, base):
    found = serve_maps.describe(folder)
    for file in found["files"]:
        if file["bytes"] > LARGEST:
            sys.exit(f"{file['name']} is too large for GitHub: {file['bytes']} bytes")
    names = {area["id"]: area["name"] for area in areas("all")}
    return {**found, "name": names.get(found["id"], found["name"]), "base": base}


def make_list(folder):
    newest = {}
    for path in folder.glob("*.json"):
        found = json.loads(path.read_text())
        if found["id"] not in newest or found["created"] > newest[found["id"]]["created"]:
            newest[found["id"]] = found
    if not newest:
        sys.exit("There are no maps to list")
    return {"formatVersion": 1, "maps": sorted(newest.values(), key=lambda found: found["name"])}


def main():
    match sys.argv[1:]:
        case ["areas", wanted]:
            answer = areas(wanted)
        case ["entry", folder, base]:
            answer = entry(pathlib.Path(folder), base)
        case ["list", folder]:
            answer = make_list(pathlib.Path(folder))
        case _:
            sys.exit(__doc__)
    print(json.dumps(answer, ensure_ascii=False))


if __name__ == "__main__":
    main()
