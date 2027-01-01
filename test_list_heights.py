import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent


class ListHeights(unittest.TestCase):
    def needed(self, *tiles):
        with tempfile.TemporaryDirectory() as folder:
            for tile in tiles:
                path = pathlib.Path(folder, tile)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            done = subprocess.run([sys.executable, HERE / "list-heights.py", folder], capture_output=True, text=True)
            return done.returncode, done.stdout.split()

    def test_each_square_degree_once(self):
        # 49.5 and 49.75 north, 6.0 east: the same square degree. The third is one further north.
        tiles = [f"2/000/{row * 1440 + column:06}.gph" for row, column in ((558, 744), (559, 744), (560, 744))]
        tiles = [f"{t[:2]}{t[2:6]}{t[6:9]}/{t[9:]}" for t in tiles]
        self.assertEqual(self.needed(*tiles, "1/050/226.gph", "0/003/106.gph"), (0, ["N49/N49E006", "N50/N50E006"]))

    def test_west_of_greenwich_and_south_of_the_equator(self):
        number = f"{(90 * 4 - 1) * 1440 + 180 * 4 - 1:09}"
        self.assertEqual(self.needed(f"2/{number[:3]}/{number[3:6]}/{number[6:]}.gph"), (0, ["S01/S01W001"]))

    def test_no_roads_is_a_mistake(self):
        self.assertNotEqual(self.needed("0/003/106.gph")[0], 0)


if __name__ == "__main__":
    unittest.main()
