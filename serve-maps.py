#!/usr/bin/env python3
"""Offers the maps in Regions/ to the iPhone over your own Wi-Fi.

    python3 Tools/region/serve-maps.py

Then open Maps in Switchback. The iPhone finds this Mac by itself. Stop with Control-C.
Only finished maps are offered, nothing else on this Mac.

    python3 Tools/region/serve-maps.py --write-list

writes Regions/maps.json instead, so that the folder can be put on any web server.
"""
import argparse
import hashlib
import http.server
import json
import pathlib
import re
import shutil
import socketserver
import subprocess
import sys

FILES = ["manifest.json", "valhalla_tiles.tar", "map.pmtiles", "places.tsv", "trails.tsv"]
KNOWN_SUMS = {}


def checksum(path):
    """The SHA-256 of a file, read again only after the file has changed."""
    state = path.stat()
    key = (str(path), state.st_size, state.st_mtime_ns)
    if key not in KNOWN_SUMS:
        with path.open("rb") as file:
            KNOWN_SUMS[key] = hashlib.file_digest(file, "sha256").hexdigest()
    return KNOWN_SUMS[key]


def describe(folder):
    """One finished map, as the app wants to read it."""
    manifest = json.loads((folder / "manifest.json").read_text())
    if manifest["formatVersion"] != 1 or folder.name != f"{manifest['id']}.region":
        raise ValueError("its name or format is not the expected one")
    files = [folder / name for name in FILES if (folder / name).is_file()]
    return {
        "id": manifest["id"],
        "name": manifest["id"].title(),
        "created": manifest["created"],
        "files": [{"name": file.name, "bytes": file.stat().st_size, "sha256": checksum(file)} for file in files],
        **({"heights": True} if manifest.get("heights") else {}),
    }


def list_maps(root):
    maps = []
    for folder in sorted(root.glob("*.region")):
        try:
            maps.append(describe(folder))
        except (OSError, ValueError, KeyError) as problem:
            print(f"Leaving out {folder.name}: {problem}", file=sys.stderr)
    return {"formatVersion": 1, "maps": maps}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if self.path == "/maps.json":
            return self.send(json.dumps(list_maps(self.server.root)).encode())
        # Only exactly these names, so that no path can lead anywhere else.
        match = re.fullmatch(r"/([a-z0-9][a-z0-9-]*\.region)/([a-z_.]+)", self.path)
        if not match or match[2] not in FILES or not (path := self.server.root / match[1] / match[2]).is_file():
            return self.send_error(404)
        self.send_file(path)

    def send(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path):
        state = path.stat()
        size, tag = state.st_size, f'"{state.st_size}-{state.st_mtime_ns}"'
        start, end = 0, size
        wanted = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if wanted and self.headers.get("If-Range", tag) == tag:
            start = int(wanted[1])
            end = min(int(wanted[2]) + 1, size) if wanted[2] else size
            if start >= end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end - 1}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(end - start))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", tag)
        self.end_headers()
        with path.open("rb") as file:
            file.seek(start)
            left = end - start
            while left and (piece := file.read(min(left, 1 << 20))):
                try:
                    self.wfile.write(piece)
                except (BrokenPipeError, ConnectionResetError):
                    self.close_connection = True
                    return
                left -= len(piece)

    def log_message(self, text, *values):
        if self.server.verbose:
            super().log_message(text, *values)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # Python's own version also looks up this Mac's name, which can take many seconds.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def make_server(root, port, address="", verbose=False):
    server = Server((address, port), Handler)
    server.root, server.verbose = root, verbose
    return server


def main():
    here = pathlib.Path(__file__).resolve().parent
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--folder", type=pathlib.Path, default=here.parent.parent / "Regions")
    options.add_argument("--port", type=int, default=8765)
    options.add_argument("--write-list", action="store_true")
    options = options.parse_args()

    listed = list_maps(options.folder)
    if not listed["maps"]:
        sys.exit(f"There are no finished maps in {options.folder}")
    if options.write_list:
        target = options.folder / "maps.json"
        target.write_text(json.dumps(listed, indent=1))
        return print(f"Wrote {target}")

    server = make_server(options.folder, options.port, verbose=True)
    announcer = None
    if shutil.which("dns-sd"):
        host = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True).stdout.strip() + ".local"
        announcer = subprocess.Popen(
            ["dns-sd", "-R", "Switchback maps", "_switchback._tcp", ".", str(options.port), f"host={host}", f"port={options.port}"],
            stdout=subprocess.DEVNULL)
        print(f"Offering {', '.join(entry['name'] for entry in listed['maps'])} at http://{host}:{options.port}")
    print("Open Maps in Switchback on your iPhone. Both need the same Wi-Fi. Stop with Control-C.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        if announcer:
            announcer.terminate()


if __name__ == "__main__":
    main()
