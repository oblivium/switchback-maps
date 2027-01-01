"""Run with: python3 test_serve_maps.py"""
import hashlib
import http.client
import importlib.util
import json
import pathlib
import tempfile
import threading
import unittest

spec = importlib.util.spec_from_file_location("serve_maps", pathlib.Path(__file__).with_name("serve-maps.py"))
serve_maps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve_maps)


class ServeMapsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        (self.root / "secret.txt").write_text("secret")
        self.make("saar-land", b"0123456789")
        server = serve_maps.make_server(self.root, 0, "127.0.0.1")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def make(self, name, tiles):
        region = self.root / f"{name}.region"
        region.mkdir(exist_ok=True)
        (region / "valhalla_tiles.tar").write_bytes(tiles)
        (region / "notes.txt").write_text("private")
        (region / "manifest.json").write_text(json.dumps({"formatVersion": 1, "id": name, "created": "2026-12-31", "tarBytes": len(tiles)}))

    def get(self, path, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", path, headers=headers)
        answer = connection.getresponse()
        body = answer.read()
        connection.close()
        return answer, body

    def test_lists_maps_with_checksums(self):
        answer, body = self.get("/maps.json")
        self.assertEqual(answer.status, 200)
        listed = json.loads(body)
        self.assertEqual(listed["formatVersion"], 1)
        (entry,) = listed["maps"]
        self.assertEqual((entry["id"], entry["name"], entry["created"]), ("saar-land", "Saar-Land", "2026-12-31"))
        files = {file["name"]: file for file in entry["files"]}
        self.assertEqual(set(files), {"manifest.json", "valhalla_tiles.tar"})
        self.assertEqual(files["valhalla_tiles.tar"]["bytes"], 10)
        self.assertEqual(files["valhalla_tiles.tar"]["sha256"], hashlib.sha256(b"0123456789").hexdigest())

    def test_lists_a_rebuilt_map_anew(self):
        self.get("/maps.json")
        self.make("saar-land", b"9876543210ab")
        files = {file["name"]: file for file in json.loads(self.get("/maps.json")[1])["maps"][0]["files"]}
        self.assertEqual(files["valhalla_tiles.tar"]["sha256"], hashlib.sha256(b"9876543210ab").hexdigest())

    def test_sends_whole_files_and_parts(self):
        path = "/saar-land.region/valhalla_tiles.tar"
        whole, body = self.get(path)
        self.assertEqual((whole.status, body), (200, b"0123456789"))
        tag = whole.headers["ETag"]
        part, body = self.get(path, Range="bytes=4-", **{"If-Range": tag})
        self.assertEqual((part.status, body, part.headers["Content-Range"]), (206, b"456789", "bytes 4-9/10"))
        part, body = self.get(path, Range="bytes=2-3")
        self.assertEqual((part.status, body), (206, b"23"))
        # The file has changed since: the start of the old one is of no use.
        whole, body = self.get(path, Range="bytes=4-", **{"If-Range": '"other"'})
        self.assertEqual((whole.status, body), (200, b"0123456789"))
        self.assertEqual(self.get(path, Range="bytes=99-")[0].status, 416)

    def test_sends_nothing_else(self):
        for path in ["/secret.txt", "/", "/saar-land.region/", "/saar-land.region/notes.txt", "/saar-land.region/../secret.txt",
                     "/..%2fsecret.txt", "/saar-land.region/%2e%2e/secret.txt", "//etc/passwd"]:
            answer, body = self.get(path)
            self.assertEqual(answer.status, 404, path)
            self.assertNotIn(b"secret\n", body)


class HeightsInTheList(unittest.TestCase):
    def test_says_which_maps_have_heights(self):
        with tempfile.TemporaryDirectory() as root:
            for name, more in (("new", {"heights": True}), ("old", {})):
                region = pathlib.Path(root) / f"{name}.region"
                region.mkdir()
                (region / "manifest.json").write_text(json.dumps({"formatVersion": 1, "id": name, "created": "2027-01-01", "tarBytes": 0, **more}))
                (region / "valhalla_tiles.tar").write_bytes(b"")
            new, old = serve_maps.list_maps(pathlib.Path(root))["maps"]
        self.assertIs(new["heights"], True)
        self.assertNotIn("heights", old)


if __name__ == "__main__":
    unittest.main()
