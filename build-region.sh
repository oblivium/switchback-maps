#!/bin/bash
# Builds an offline map region from OpenStreetMap data.
# Usage: build-region.sh <geofabrik-path> <region-id> [output-dir]
#   e.g. build-region.sh europe/luxembourg luxembourg
set -euo pipefail

if [[ $# -lt 2 || ! "$2" =~ ^[a-z0-9][a-z0-9-]*$ ]]; then
  echo "Usage: $0 <geofabrik-path> <region-id> [output-dir]   (region-id: a-z, 0-9, -)" >&2
  exit 1
fi

here="$(cd "$(dirname "$0")" && pwd)"
source_path="$1"; id="$2"; out="${3:-$here/../../Regions}"
venv="$here/.venv"; work="$here/.work/$id"
url="https://download.geofabrik.de/${source_path}-latest.osm.pbf"

# Leave nothing half-finished behind, whatever goes wrong.
incoming=""
trap 'rm -rf "$work" ${incoming:+"$incoming"}' EXIT

# Downloads, and tries again for about half an hour while a site cannot be reached or a download
# breaks off. An answer such as "not found" (22) counts at once.
fetch() {
  local pause code
  for pause in ${PAUSES:-30 60 120 240 480 900} last; do
    code=0
    curl --fail --silent --show-error --location --connect-timeout 30 "$@" || code=$?
    if [[ "$code" == 0 || "$code" == 22 ]]; then return "$code"; fi
    if [[ "$pause" == last ]]; then echo "Could not reach the site. Giving up." >&2; return "$code"; fi
    echo "Trying again in $pause seconds..." >&2
    sleep "$pause"
  done
}

if [[ ! -f "$venv/.ready" ]]; then
  echo "Installing map tools..."
  python3 -m venv "$venv"
  "$venv/bin/pip" install --quiet --disable-pip-version-check pyvalhalla==3.9.1 osmium==4.4.0
  touch "$venv/.ready"
fi
bin="$(echo "$venv"/lib/python3*/site-packages/valhalla/bin)"

# The tool that cuts the map picture. Pinned, and refused if it is not exactly this file.
pmtiles="$here/.tools/pmtiles-1.31.2"
if [[ ! -x "$pmtiles" ]]; then
  echo "Installing pmtiles..."
  mkdir -p "$here/.tools"
  case "$(uname -sm)" in
    "Darwin arm64") package=go-pmtiles-1.31.2_Darwin_arm64.zip
      sum=40528f7f616fcbf91207cd48c8fc023d213f6d86c0cbf1f748732803d1880f3d ;;
    "Linux x86_64") package=go-pmtiles_1.31.2_Linux_x86_64.tar.gz
      sum=3ed7dbf4ec2e6dfe5e25b6f70d1ffc932729f93c86db353bf514dd71010a312f ;;
    *) echo "No pmtiles known for this kind of computer: $(uname -sm)" >&2; exit 1 ;;
  esac
  fetched="$(mktemp -d)"
  fetch --output "$fetched/pmtiles.zip" \
    "https://github.com/protomaps/go-pmtiles/releases/download/v1.31.2/$package"
  if ! echo "$sum  $fetched/pmtiles.zip" | shasum -a 256 -c --status; then
    rm -rf "$fetched"
    echo "The pmtiles download is not the expected file" >&2
    exit 1
  fi
  if [[ "$package" == *.zip ]]; then
    unzip -q "$fetched/pmtiles.zip" pmtiles -d "$fetched"
  else
    tar -xzf "$fetched/pmtiles.zip" -C "$fetched" pmtiles
  fi
  mv "$fetched/pmtiles" "$pmtiles"
  rm -rf "$fetched"
fi

code=0
headers="$(fetch --head "$url")" || code=$?
if [[ "$code" != 0 ]]; then
  if [[ "$code" == 22 ]]; then echo "No map found at $url" >&2; fi
  exit 1
fi
size="$(tr -d '\r' <<<"$headers" | awk 'tolower($1)=="content-length:"{n=$2} END{print n+0}')"
if [[ "$size" -lt 1000 ]]; then
  echo "Could not read the size of $url" >&2
  exit 1
fi

mkdir -p "$work/tiles" "$out"
out="$(cd "$out" && pwd)"
need="$(( size * 8 + 5000000000 ))"
for place in "$work" "$out"; do   # these can be on different disks
  have="$(( $(df -Pk "$place" | awk 'NR==2{print $4}') * 1024 ))"
  if [[ "$have" -lt "$need" ]]; then
    echo "Need $(( need / 1000000000 + 1 )) GB free, have $(( have / 1000000000 )) GB ($place)" >&2
    exit 1
  fi
done

echo "Downloading $(( size / 1000000 )) MB..."
fetch --output "$work/map.osm.pbf" "$url"

echo "Building roads..."
"$venv/bin/python" -m valhalla.valhalla_build_config \
  --mjolnir-tile-dir "$work/tiles" --mjolnir-tile-extract "$work/valhalla_tiles.tar" \
  --mjolnir-admin "$work/admins.sqlite" --mjolnir-timezone "" \
  --additional-data-elevation "$work/heights" > "$work/config.json"
mkdir "$work/heights"
log="$here/.work/$id.log"
run() { "$@" >> "$log" 2>&1 || { echo "Failed: $(basename "$1"). Last lines of $log:" >&2; tail -5 "$log" >&2; exit 1; }; }
: > "$log"
run "$bin/valhalla_build_admins" -c "$work/config.json" "$work/map.osm.pbf"   # must finish before the tiles
# In two parts, because the roads say which height files are needed.
run "$bin/valhalla_build_tiles" -c "$work/config.json" --end restrictions "$work/map.osm.pbf"
"$venv/bin/python" "$here/list-heights.py" "$work/tiles" > "$work/heights.txt"
echo "Downloading heights, $(wc -l < "$work/heights.txt" | tr -d ' ') files..."
while read -r square; do
  mkdir -p "$work/heights/${square%/*}"
  fetch --output "$work/heights/$square.hgt.gz" "https://s3.amazonaws.com/elevation-tiles-prod/skadi/$square.hgt.gz"
  gzip -t "$work/heights/$square.hgt.gz"
done < "$work/heights.txt"
echo "Adding heights..."
run "$bin/valhalla_build_tiles" -c "$work/config.json" --start elevation "$work/map.osm.pbf"
rm -rf "$work/heights"
run "$venv/bin/python" -m valhalla.valhalla_build_extract -c "$work/config.json"

region="$work/$id.region"
mkdir "$region"
mv "$work/valhalla_tiles.tar" "$region/"
echo "Cutting the map picture..."
planet=""
for days in 0 1 2 3 4 5 6 7; do
  candidate="https://build.protomaps.com/$(python3 -c "import datetime as d; print((d.datetime.now(d.timezone.utc) - d.timedelta($days)).strftime('%Y%m%d'))").pmtiles"
  if fetch --head --output /dev/null "$candidate" 2> /dev/null; then planet="$candidate"; break; fi
done
if [[ -z "$planet" ]]; then
  echo "No recent map picture found at build.protomaps.com" >&2
  exit 1
fi
box="$("$venv/bin/python" -c 'import osmium, sys
b = osmium.io.Reader(sys.argv[1]).header().box()
print(b.bottom_left.lon, b.bottom_left.lat, b.top_right.lon, b.top_right.lat, sep=",")' "$work/map.osm.pbf")"
run "$pmtiles" extract "$planet" "$region/map.pmtiles" --bbox="$box" --maxzoom=14

echo "Listing fuel, food and other places..."
run "$venv/bin/python" "$here/build-places.py" "$work/map.osm.pbf" "$region/places.tsv"

echo "Listing unpaved roads..."
run "$venv/bin/python" "$here/build-trails.py" "$region/valhalla_tiles.tar" "$region/trails.tsv"

"$venv/bin/python" "$here/check-region.py" --write-manifest "$region" "$id" "$work/map.osm.pbf"
"$venv/bin/python" "$here/check-region.py" "$region"

# The older copy stays until the new one is complete and in the same folder. Copying to another
# disk can fail halfway; renaming within a folder cannot.
incoming="$out/.$id.incoming"
rm -rf "$incoming"
mv "$region" "$incoming"
old="$out/.$id.old"
rm -rf "$old"
if [[ -e "$out/$id.region" ]]; then mv "$out/$id.region" "$old"; fi
if ! mv "$incoming" "$out/$id.region"; then
  if [[ -e "$old" ]]; then mv "$old" "$out/$id.region"; fi
  echo "Could not put the new region in place. The old one is unchanged." >&2
  exit 1
fi
rm -rf "$old"
rm -f "$log"
echo "Done: $out/$id.region ($(du -sh "$out/$id.region" | cut -f1 | tr -d ' '))"
