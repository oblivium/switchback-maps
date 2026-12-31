"""Run with: python3 test_release_maps.py"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent


def run(*words):
    return subprocess.run([sys.executable, HERE / "release-maps.py", *map(str, words)], capture_output=True, text=True)


class ReleaseMapsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)

    def entry(self, map_id, created="2026-12-31"):
        region = self.root / f"{map_id}.region"
        region.mkdir(exist_ok=True)
        (region / "valhalla_tiles.tar").write_bytes(b"tiles")
        (region / "manifest.json").write_text(json.dumps({"formatVersion": 1, "id": map_id, "created": created}))
        done = run("entry", region, f"https://example.org/{map_id}-{created}")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_entry_has_name_address_and_checksums(self):
        entry = self.entry("bayern")
        self.assertEqual((entry["id"], entry["name"], entry["base"]), ("bayern", "Bavaria", "https://example.org/bayern-2026-12-31"))
        self.assertEqual({file["name"] for file in entry["files"]}, {"manifest.json", "valhalla_tiles.tar"})

    def test_list_keeps_the_newest_of_each_map(self):
        entries = self.root / "entries"
        entries.mkdir()
        for number, (map_id, created) in enumerate([("bayern", "2027-01-31"), ("luxembourg", "2026-12-31"), ("bayern", "2026-12-31")]):
            (entries / f"{number}.json").write_text(json.dumps(self.entry(map_id, created)))
        done = run("list", entries)
        self.assertEqual(done.returncode, 0, done.stderr)
        listed = json.loads(done.stdout)
        self.assertEqual(listed["formatVersion"], 1)
        self.assertEqual([(m["name"], m["created"]) for m in listed["maps"]], [("Bavaria", "2027-01-31"), ("Luxembourg", "2026-12-31")])

    def test_empty_list_is_refused(self):
        self.assertNotEqual(run("list", self.root).returncode, 0)

    def test_areas_to_build(self):
        chosen = run("areas", "bayern luxembourg")
        self.assertEqual([area["id"] for area in json.loads(chosen.stdout)], ["luxembourg", "bayern"])
        self.assertEqual(len(json.loads(run("areas", "all").stdout)), 24)
        self.assertNotEqual(run("areas", "atlantis").returncode, 0)

    def test_too_large_for_github(self):
        region = self.root / "bayern.region"
        self.entry("bayern")
        with (region / "map.pmtiles").open("wb") as file:
            file.truncate(2 << 30)
        done = run("entry", region, "https://example.org/x")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("map.pmtiles", done.stderr)


if __name__ == "__main__":
    unittest.main()
