import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent


class ReachingTheMapData(unittest.TestCase):
    """Runs the real script with a stand-in for curl that gives the wanted exit codes, one per call."""

    def build(self, *codes):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            shutil.copy(HERE / "build-region.sh", folder)
            (folder / ".venv").mkdir()
            (folder / ".venv/.ready").touch()
            (folder / ".tools").mkdir()
            for name in (".tools/pmtiles-1.31.2", "curl"):
                (folder / name).write_text(
                    '#!/bin/bash\necho call >> "$CALLS"\nn=$(wc -l < "$CALLS")\nset -- $CODES\n'
                    '[ "$n" -gt $# ] && exit 22\nexit "${!n}"\n')
                (folder / name).chmod(0o755)
            calls = folder / "calls"
            done = subprocess.run(
                ["bash", folder / "build-region.sh", "europe/nowhere", "nowhere", folder / "out"],
                env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", "CALLS": str(calls),
                     "CODES": " ".join(map(str, codes)), "PAUSES": "0 0 0"},
                capture_output=True, text=True, timeout=30)
            return done, len(calls.read_text().splitlines())

    def test_tries_again_when_the_site_cannot_be_reached(self):
        done, calls = self.build(7, 7, 22)
        self.assertEqual(calls, 3)
        self.assertIn("No map found", done.stderr)

    def test_gives_up_in_the_end(self):
        done, calls = self.build(7, 7, 7, 7, 7, 7)
        self.assertEqual(calls, 4)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("Could not reach", done.stderr)

    def test_does_not_wait_for_a_map_that_does_not_exist(self):
        done, calls = self.build(22)
        self.assertEqual(calls, 1)
        self.assertIn("No map found", done.stderr)

    def test_the_real_curl_reports_a_refused_connection(self):
        # curl 8.14.1 says all is well after a failure when it is told to --retry by itself.
        script = (HERE / "build-region.sh").read_text()
        fetch = script[script.index("fetch() {"):script.index("\n}\n", script.index("fetch() {")) + 3]
        done = subprocess.run(["bash", "-c", fetch + "fetch --head http://127.0.0.1:9"],
                              env={**os.environ, "PAUSES": "0"}, capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 7, done.stderr)
        self.assertEqual(done.stderr.count("Trying again"), 1)


if __name__ == "__main__":
    unittest.main()
