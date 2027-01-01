import datetime
import importlib.util
import io
import pathlib
import tarfile
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("check_region", pathlib.Path(__file__).parent / "check-region.py")
check_region = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_region)


class EditionTests(unittest.TestCase):
    """The app offers a map as newer when its edition comes later in the alphabet."""

    def edition(self, *time):
        return check_region.edition(datetime.datetime(*time, tzinfo=datetime.timezone.utc))

    def test_later_on_the_same_day_is_newer(self):
        self.assertLess(self.edition(2026, 12, 31, 9, 5), self.edition(2026, 12, 31, 20, 45))
        self.assertLess(self.edition(2026, 12, 31, 23, 59), self.edition(2027, 1, 1, 0, 0))

    def test_newer_than_a_map_that_only_has_a_date(self):
        self.assertLess("2026-12-31", self.edition(2026, 12, 31, 0, 0))
        self.assertLess(self.edition(2026, 12, 31, 23, 59), "2027-01-01")

    def test_can_be_part_of_a_web_address(self):
        self.assertEqual(self.edition(2026, 12, 31, 20, 45), "2026-12-31T2045")


class HeightTests(unittest.TestCase):
    """The header of a road tile, with the numbers that matter here."""

    def missing(self, **tiles):
        from types import SimpleNamespace
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            tar = pathlib.Path(folder, "tiles.tar")
            with tarfile.open(tar, "w") as archive:
                for name in tiles:
                    tile = tarfile.TarInfo(f"{name}.gph")
                    tile.size = len(name)
                    archive.addfile(tile, io.BytesIO(name.encode()))
            headers = mock.Mock(from_bytes=lambda data: SimpleNamespace(**dict(zip(("has_elevation", "directededgecount"), tiles[data.decode()]))))
            with mock.patch("valhalla.baldr.GraphTileHeader", headers):
                return check_region.without_heights(tar)

    def test_finds_road_tiles_without_heights(self):
        self.assertEqual(self.missing(good=(True, 12), bad=(False, 1)), ["bad.gph"])

    def test_tiles_without_roads_need_no_heights(self):
        # The engine adds them where a road only passes by, such as on a lake.
        self.assertEqual(self.missing(lake=(False, 0)), [])


if __name__ == "__main__":
    unittest.main()
